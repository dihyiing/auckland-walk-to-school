"""Export aggregate layers for the static web map in web/.

Run: uv run python -m schoolwalk.webmap

Privacy: only zone-level aggregates and crossing points (road infrastructure)
are written. Nothing from data/processed/ (address points, per-address
distances, SA1 counts) is read or exported.
"""

import json

import geopandas as gpd
import pandas as pd
from shapely.geometry import GeometryCollection, MultiPolygon, Polygon, mapping

from .paths import INTERIM, OUTPUTS, REPO

WEB = REPO / "web"
DATA_OUT = WEB / "data"
SIMPLIFY_M = 15
ROUND = 5

# Exported zone fields: source column -> short name used in the page.
ZONE_FIELDS = {
    "SchoolID": "id",
    "Org_Name": "name",
    "Org_Type": "type",
    "children_est": "kids",
    "median_walk_m": "walk_m",
    "kids_share_<=1.3 km": "b13",
    "kids_share_1.3-2.3 km": "b23",
    "kids_share_2.3-3.2 km": "b32",
    "kids_share_>3.2 km": "bfar",
    "kids_share_nearest_other zone": "other",
    "kids_share_unprotected_busy_crossing": "cross",
    "median_busy_road_m": "busy_m",
    "urban_rural": "urban",
    "ranked": "ranked",
    "flag_written_only": "written_only",
}


def polygons_only(g):
    """Keep only polygonal parts (some zones are GeometryCollections)."""
    if isinstance(g, (Polygon, MultiPolygon)):
        return g
    if isinstance(g, GeometryCollection):
        parts = []
        for p in g.geoms:
            if isinstance(p, Polygon):
                parts.append(p)
            elif isinstance(p, MultiPolygon):
                parts.extend(p.geoms)
        return MultiPolygon(parts) if parts else None
    return None


def rounded(obj):
    if isinstance(obj, float):
        return round(obj, ROUND)
    if isinstance(obj, (list, tuple)):
        return [rounded(x) for x in obj]
    return obj


def clean(v):
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    if hasattr(v, "item"):
        v = v.item()
    return v


def write_geojson(path, features):
    fc = {"type": "FeatureCollection", "features": features}
    path.write_text(json.dumps(fc, separators=(",", ":"), ensure_ascii=False))
    return path.stat().st_size


def zones() -> int:
    z = gpd.read_file(INTERIM / "zones.gpkg", layer="zones")
    z["geometry"] = z.geometry.apply(polygons_only)
    z = z[z.geometry.notna() & ~z.geometry.is_empty]
    z["geometry"] = z.geometry.simplify(SIMPLIFY_M, preserve_topology=True)

    s = pd.read_csv(OUTPUTS / "zone_summary.csv")
    r = pd.read_csv(OUTPUTS / "route_by_zone.csv")
    r = r[["SchoolID", "kids_share_unprotected_busy_crossing", "median_busy_road_m"]]
    z = z[["SchoolID", "geometry"]].merge(s, on="SchoolID", how="inner").merge(r, on="SchoolID", how="left")
    z = z.to_crs("EPSG:4326")

    # Draw large zones first so small, overlapping zones sit on top and stay clickable.
    z = z.assign(_area=z.to_crs("EPSG:2193").area).sort_values("_area", ascending=False)

    feats = []
    for _, row in z.iterrows():
        props = {short: clean(row.get(col)) for col, short in ZONE_FIELDS.items()}
        for k in ("kids", "walk_m", "busy_m"):
            if props[k] is not None:
                props[k] = round(props[k])
        props["ranked"] = bool(props["ranked"])
        props["written_only"] = bool(props["written_only"])
        geom = mapping(row.geometry)
        geom = {"type": geom["type"], "coordinates": rounded(geom["coordinates"])}
        feats.append({"type": "Feature", "properties": props, "geometry": geom})
    size = write_geojson(DATA_OUT / "zones.geojson", feats)
    print(f"zones: {len(feats)} features, {size / 1e6:.2f} MB")
    return size


def crossings() -> int:
    c = pd.read_csv(OUTPUTS / "route_unprotected_crossings.csv")
    feats = []
    for rank, row in enumerate(c.itertuples(index=False), start=1):
        feats.append({
            "type": "Feature",
            "properties": {
                "rank": rank,
                "kids": round(float(row.children_est)),
                "road": clean(row.busy_road),
                "schools": clean(row.schools),
                "crashes": int(row.ped_cycle_crashes_30m),
                "evidence": clean(getattr(row, "osm_evidence", None)),
            },
            "geometry": {"type": "Point", "coordinates": [round(row.lon, ROUND), round(row.lat, ROUND)]},
        })
    size = write_geojson(DATA_OUT / "crossings.geojson", feats)
    print(f"crossings: {len(feats)} features, {size / 1e3:.0f} kB")
    return size


def overview() -> None:
    src = OUTPUTS / "overview.json"
    if src.exists():
        o = json.loads(src.read_text())
        keep = {k: o[k] for k in ("schools", "children_est", "children_share_by_band", "children_share_nearest") if k in o}
        (DATA_OUT / "overview.json").write_text(json.dumps(keep, indent=1))


def run() -> None:
    DATA_OUT.mkdir(parents=True, exist_ok=True)
    zones()
    crossings()
    overview()
    total = sum(p.stat().st_size for p in WEB.rglob("*") if p.is_file())
    print(f"web/ total: {total / 1e6:.2f} MB")


if __name__ == "__main__":
    run()
