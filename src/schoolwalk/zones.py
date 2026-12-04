"""Prepare home zones, schools and the study area (AOI) from the Ministry's files.

Usage:
  uv run python -m schoolwalk.zones inspect   # list layers, fields, CRS and a sample
  uv run python -m schoolwalk.zones           # write data/interim/{zones,schools,aoi}.gpkg

Checked by hand on the 2 October 2026 release (ESmaster v02102026):
- The TAB's CRS is Transverse Mercator on NZGD2000 with NZTM parameters (CM 173,
  k 0.9996, FE 1,600,000, FN 10,000,000), i.e. EPSG:2193. The data.govt.nz note
  saying NZMG is out of date.
- Every polygon's SchoolID matches the Schools Directory.
- About one in nine polygons is invalid and is repaired with make_valid.
- The release notes list schools whose zone is now a written description only; for
  those the polygon may be out of date, so they are flagged, not dropped.
- Zones with an effective date after the analysis date are the zones for the coming
  year; they are kept and flagged.

MVP scope: Auckland Region state (not integrated) primary schools, i.e. Contributing
and Full Primary, with a home zone. A place at a state-integrated school depends on
a special-character connection, so it is not a guaranteed place.
"""

from __future__ import annotations

import datetime as dt
import sys
import zipfile

import geopandas as gpd
import pandas as pd
import pyogrio
import shapely

from .paths import CRS, INTERIM, MANUAL, RAW

ZIP_GLOB = "Enrolment*scheme*master*.zip"
MVP_TYPES = {"Contributing", "Full Primary"}
# School types that teach Years 1-6; used for "nearest school a child could attend".
PRIMARY_TYPES = {"Contributing", "Full Primary", "Composite", "Composite (Year 1-10)"}
# From the release notes of ESmaster v02102026: zone is now a written description only.
WRITTEN_ONLY = {25, 28, 135, 254, 316, 494, 1383, 1463, 1663, 2824, 2865, 2926, 2947, 2949, 2992, 3031, 3073, 3503}
AOI_BUFFER_M = 2000  # lets routes leave a zone and reach schools just outside it


def zone_zip():
    hits = sorted(MANUAL.glob(ZIP_GLOB), key=lambda p: p.stat().st_mtime)
    if not hits:
        sys.exit(f"Put Enrolmentschememaster.zip in {MANUAL} (download it in a browser from Education Counts)")
    return hits[-1]


def tab_path() -> str:
    z = zone_zip()
    with zipfile.ZipFile(z) as zf:
        tabs = [n for n in zf.namelist() if n.lower().endswith(".tab")]
    if len(tabs) != 1:
        sys.exit(f"expected one .TAB in {z.name}, found {tabs}")
    return f"/vsizip/{z}/{tabs[0]}"


def inspect() -> None:
    path = tab_path()
    info = pyogrio.read_info(path)
    print(f"{path}: {info['features']} features, CRS {info['crs']}")
    print("fields:", list(info["fields"]))
    print(pyogrio.read_dataframe(path, max_features=5, read_geometry=False).to_string())


def directory() -> pd.DataFrame:
    p = sorted((RAW / "moe_schools").glob("*/schools_directory.csv"))
    if not p:
        sys.exit("run `uv run python -m schoolwalk.fetch schools` first")
    return pd.read_csv(p[-1])


def polygonal(g):
    """Polygon parts only: make_valid can leave stray lines in a GeometryCollection,
    and a collection has no boundary to measure distance to."""
    parts = [q for p in getattr(g, "geoms", [g]) for q in getattr(p, "geoms", [p]) if q.geom_type == "Polygon"]
    return shapely.union_all(parts) if parts else None


def one_zone_per_school(z: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Reduce schools with several polygons to the zone for Years 1-6.

    In the 2 October 2026 release this affects two Auckland primaries:
    Balmoral School has Zone A (Years 1-6) inside Zone B (Years 7-8): keep Zone A.
    Whenuapai School has its zone plus a temporary extension: dissolve the two.
    """
    out = []
    for _, g in z.groupby("SchoolID", sort=False):
        if len(g) == 1:
            out.append(g)
            continue
        junior = g[g.PolyName.str.contains(r"(?:yrs?|years?)\s*1\s*-\s*6", case=False, regex=True)]
        if len(junior) == 1:
            out.append(junior)
        elif g.PolyName.str.contains("extension", case=False).sum() != len(g) - 1:
            # Neither known case: do not guess which polygons belong together.
            sys.exit(f"school {g.SchoolID.iloc[0]} has {len(g)} zone polygons of an unknown kind: "
                     f"{list(g.PolyName)}; decide how to combine them in one_zone_per_school")
        else:
            first = g.iloc[[0]].copy()
            first["geometry"] = [g.union_all()]
            first["PolyName"] = " + ".join(g.PolyName)
            first["EffectiveDate"] = g.EffectiveDate.max()
            out.append(first)
    return gpd.GeoDataFrame(pd.concat(out), crs=z.crs)


def prepare(today: str | None = None) -> None:
    today = today or dt.date.today().isoformat()
    z = gpd.read_file(tab_path()).set_crs(CRS, allow_override=True)
    z["geometry"] = z.geometry.make_valid().map(polygonal)
    z = z[z.geometry.notna() & ~z.geometry.is_empty]
    d = directory()

    z = z.merge(d, left_on="SchoolID", right_on="School_Id", how="left", validate="many_to_one")
    if z.School_Id.isna().any():
        sys.exit(f"zone SchoolIDs not in the directory: {sorted(z.loc[z.School_Id.isna(), 'SchoolID'])}")

    mvp = z[(z.Regional_Council == "Auckland Region") & (z.Authority == "State") & z.Org_Type.isin(MVP_TYPES)].copy()
    mvp = one_zone_per_school(mvp)
    mvp["flag_written_only"] = mvp.SchoolID.isin(WRITTEN_ONLY)
    mvp["flag_future_zone"] = pd.to_datetime(mvp.EffectiveDate) > pd.Timestamp(today)
    mvp = mvp[["SchoolID", "Org_Name", "Org_Type", "ApprovalDate", "EffectiveDate",
               "flag_written_only", "flag_future_zone", "geometry"]]

    aoi = gpd.GeoDataFrame(geometry=[mvp.union_all().buffer(AOI_BUFFER_M)], crs=CRS)

    # Every state school teaching Years 1-6 inside the AOI, from any region.
    # Proposed schools are kept and flagged: their zones are already in the file
    # (e.g. Te Pae School, Westgate, opening 1 January 2027).
    s = d[(d.Authority == "State") & d.Org_Type.isin(PRIMARY_TYPES)].copy()
    s["proposed"] = s.Status.eq("Proposed")
    s = gpd.GeoDataFrame(s, geometry=gpd.points_from_xy(s.Longitude, s.Latitude), crs=4326).to_crs(CRS)
    s = s[s.within(aoi.geometry.iloc[0])]
    s["zoned"] = s.Enrolment_Scheme.eq("Yes")
    s["in_mvp"] = s.School_Id.isin(mvp.SchoolID)
    s = s[["School_Id", "Org_Name", "Org_Type", "zoned", "in_mvp", "proposed", "Total", "geometry"]]

    missing = set(mvp.SchoolID) - set(s.School_Id)
    if missing:
        sys.exit(f"MVP schools whose point falls outside the AOI: {missing}")

    INTERIM.mkdir(parents=True, exist_ok=True)
    mvp.to_file(INTERIM / "zones.gpkg")
    s.to_file(INTERIM / "schools.gpkg")
    aoi.to_file(INTERIM / "aoi.gpkg")
    print(f"zones: {len(mvp)} schools ({mvp.flag_written_only.sum()} written-description only, "
          f"{mvp.flag_future_zone.sum()} with a zone effective after {today})")
    print(f"schools in AOI teaching Years 1-6: {len(s)} ({s.zoned.sum()} zoned, {(~s.zoned).sum()} open enrolment)")
    print(f"AOI: {aoi.area.iloc[0] / 1e6:,.0f} km2")


if __name__ == "__main__":
    if sys.argv[1:] == ["inspect"]:
        inspect()
    elif not sys.argv[1:]:
        prepare()
    else:
        sys.exit(__doc__)
