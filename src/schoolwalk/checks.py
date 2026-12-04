"""Checks of the inputs and results against independent records. They follow checks that the Better
Places Lab's TEAM model documents for the same Ministry files (its docs/schools.md,
version 0.12.1); the code here is our own.

Usage:
  uv run python -m schoolwalk.checks points   # school points against LINZ school grounds
  uv run python -m schoolwalk.checks zones    # zone polygons against Eagle Technology's copy
  uv run python -m schoolwalk.checks travel   # share within 1.3 km against walking in the 2023 Census

Each writes a few counts into outputs/input_checks.json. The Eagle layer is under Eagle
Technology's own terms, so it is read once into memory, compared and discarded: nothing
from it is saved or published.
"""

from __future__ import annotations

import json
import sys

import geopandas as gpd
import pandas as pd

from .paths import INTERIM, OUTPUTS, RAW

EAGLE_FS = ("https://services.arcgis.com/XTtANUDT8Va4DLwI/ArcGIS/rest/services/"
            "NZ_School_Zone_boundaries/FeatureServer/0")
OUT = OUTPUTS / "input_checks.json"


def point_offsets(points: gpd.GeoSeries, grounds: gpd.GeoSeries) -> pd.DataFrame:
    """For each school (index: school number), metres from its point to its grounds
    (0 inside) and, when inside, to the edge of the grounds. NaN where no grounds."""
    g = grounds.reindex(points.index)
    has = g.notna()
    out = pd.DataFrame({"outside_m": float("nan"), "depth_m": float("nan")}, index=points.index)
    out.loc[has, "outside_m"] = points[has].distance(g[has], align=False)
    out.loc[has, "depth_m"] = points[has].distance(g[has].boundary, align=False)
    out.loc[out.outside_m > 0, "depth_m"] = 0.0
    return out


def zone_mismatch(ours: gpd.GeoSeries, theirs: gpd.GeoSeries) -> pd.Series:
    """1 - intersection/union of each school's zone in two copies (index: school number)."""
    both = ours.index.intersection(theirs.index)
    a, b = ours.loc[both], theirs.loc[both]
    return 1 - a.intersection(b, align=False).area / a.union(b, align=False).area


def save(key: str, value: dict) -> None:
    d = json.loads(OUT.read_text()) if OUT.exists() else {}
    d[key] = value
    OUT.write_text(json.dumps(d, indent=1) + "\n")
    print(json.dumps(value, indent=1))


def points() -> None:
    p = sorted((RAW / "linz_facilities").glob("*/school_grounds_aoi.parquet"))
    if not p:
        sys.exit("run `uv run python -m schoolwalk.fetch grounds` first")
    g = gpd.read_parquet(p[-1])
    g["sid"] = pd.to_numeric(g.source_facility_id, errors="coerce")
    grounds = g.dropna(subset=["sid"]).dissolve("sid").geometry
    s = gpd.read_file(INTERIM / "schools.gpkg")
    s = s[s.in_mvp].set_index("School_Id")
    o = point_offsets(s.geometry, grounds)
    has = o.outside_m.notna()
    save("school_points", {
        "source": "LINZ NZ Facilities, fetched " + p[-1].parent.name,
        "schools": len(o),
        "no_grounds_on_record": int((~has).sum()),
        "point_inside_grounds": int((o.outside_m == 0).sum()),
        "point_outside_grounds": int((o.outside_m > 0).sum()),
        "furthest_outside_m": round(float(o.outside_m.max())),
        "inside_median_m_from_edge": round(float(o.depth_m[o.outside_m == 0].median())),
        "inside_p90_m_from_edge": round(float(o.depth_m[o.outside_m == 0].quantile(0.9))),
    })


def zones() -> None:
    from .fetch import TODAY, aoi, arcgis_paged

    z = gpd.read_file(INTERIM / "zones.gpkg").set_index("SchoolID").geometry
    e = arcgis_paged(EAGLE_FS, "1=1", "School_ID", aoi().total_bounds)
    e["geometry"] = e.geometry.make_valid()
    theirs = e.dissolve("School_ID").geometry
    m = zone_mismatch(z, theirs)
    save("zone_polygons", {
        "source": "Eagle Technology NZ School Zone boundaries, read " + TODAY + ", not kept",
        "zones": len(z),
        "in_both": len(m),
        "only_in_ministry_file": sorted(int(i) for i in z.index.difference(theirs.index)),
        "mismatch_median_pct": round(float(m.median()) * 100, 2),
        "mismatch_p90_pct": round(float(m.quantile(0.9)) * 100, 2),
        "over_1pct": {int(i): round(float(v) * 100, 1) for i, v in m[m > 0.01].sort_values(ascending=False).items()},
    })


def near_share_by_area(a: pd.DataFrame, limit_m: float) -> pd.DataFrame:
    """Per area: estimated children, and the share of them within limit_m of their nearest
    guaranteed school. `a` has one row per address and zone: address_id, area, w_kids, d_zoned."""
    one = a.sort_values("d_zoned").drop_duplicates("address_id")
    g = one.assign(near=one.w_kids * (one.d_zoned <= limit_m)).groupby("area")
    kids = g.w_kids.sum()
    return pd.DataFrame({"kids": kids, "near_share": g.near.sum() / kids.where(kids > 0)})


MIN_KIDS, MIN_STUDENTS = 50, 100  # leave out areas too small for a steady share


def travel() -> None:
    import numpy as np
    from scipy.stats import spearmanr

    from .paths import BANDS_M, CRS, PROCESSED
    from .summary import children_per_address

    p = sorted((RAW / "statsnz_census_sa2").glob("*/census2023_sa2_travel_to_education.parquet"))
    if not p:
        sys.exit("run `uv run python -m schoolwalk.fetch travel` first")
    t = gpd.read_parquet(p[-1]).to_crs(CRS)
    for c in ["walk_or_jog", "study_at_home", "total_stated"]:
        t[c] = pd.to_numeric(t[c], errors="coerce").where(lambda v: v >= 0)  # confidential cells < 0
    t["travelling"] = t.total_stated - t.study_at_home.fillna(0)
    t["walk_share"] = t.walk_or_jog / t.travelling.where(t.travelling > 0)

    a = pd.read_parquet(PROCESSED / "address_distances.parquet",
                        columns=["address_id", "d_zoned", "far_from_street"])
    a = a[np.isfinite(a.d_zoned) & ~a.far_from_street]
    w = children_per_address()
    w = gpd.sjoin(w, t[["sa2", "geometry"]], predicate="within")[["address_id", "sa2", "w_kids"]]
    a = a.merge(w.rename(columns={"sa2": "area"}), on="address_id", validate="many_to_one")
    s = near_share_by_area(a, BANDS_M[0]).join(t.set_index("sa2")[["walk_share", "travelling"]])
    s = s[(s.kids >= MIN_KIDS) & (s.travelling >= MIN_STUDENTS)].dropna()
    rho, pval = spearmanr(s.near_share, s.walk_share)
    lo, hi = s[s.near_share < 0.5], s[s.near_share >= 0.9]
    save("walking_in_census", {
        "source": "2023 Census, main means of travel to education by usual residence, SA2; fetched "
                  + p[-1].parent.name,
        "sa2_compared": len(s),
        "spearman_rho": round(float(rho), 2),
        "p_value": float(f"{pval:.1g}"),
        "median_walk_share_where_under_half_within_1300m": round(float(lo.walk_share.median()), 3),
        "sa2_under_half": len(lo),
        "median_walk_share_where_90pct_within_1300m": round(float(hi.walk_share.median()), 3),
        "sa2_90pct": len(hi),
        "note": "census counts students of every age who travel to study; a plausibility check, not a calibration",
    })


if __name__ == "__main__":
    jobs = {"points": points, "zones": zones, "travel": travel}
    if len(sys.argv) != 2 or sys.argv[1] not in jobs:
        sys.exit(__doc__)
    jobs[sys.argv[1]]()
