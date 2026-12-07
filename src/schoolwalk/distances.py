"""Walking distance from every address in a home zone to its guaranteed school and to
the nearest school a child could attend.

Usage:
  uv run python -m schoolwalk.distances    # writes data/processed/address_distances.parquet

For each address inside an MVP home zone:
  d_zoned         network metres to the zoned (guaranteed) school
  d_nearest       network metres to the nearest state school teaching Years 1-6
  nearest_id      that school; nearest_kind is
                    "zoned school"  - the guaranteed school is also the nearest
                    "overlapping zone" - nearest is another school whose zone also
                                      covers this address: also guaranteed
                    "open"          - nearest has no zone (this includes kura and
                                      other schools with their own entry criteria)
                    "other zone"    - nearest has a zone that does not cover this
                                      address: only by out-of-zone ballot
  d_straight      straight-line metres to the zoned school, for the detour ratio
  band            <=1.3 km / 1.3-2.3 km / 2.3-3.2 km / >3.2 km on d_zoned
  near_boundary   within BOUNDARY_M of the zone edge: zone membership uncertain
  far_from_street more than OFF_MAX_M from any walkable edge: distance unreliable
"""

from __future__ import annotations

import sys

import geopandas as gpd
import numpy as np
import pandas as pd
from scipy.sparse.csgraph import dijkstra

from . import network
from .paths import BANDS_M, CRS, INTERIM, PROCESSED, RAW

BOUNDARY_M = 30
OFF_MAX_M = 150
LIMIT_M = 60_000  # Dijkstra search radius per school; rural zones (e.g. Oratia) exceed 15 km on foot
BAND_LABELS = ["<=1.3 km", "1.3-2.3 km", "2.3-3.2 km", ">3.2 km"]


def latest(pattern: str):
    hits = sorted(RAW.glob(pattern))
    if not hits:
        sys.exit(f"missing {RAW / pattern}: run the fetch step first")
    return hits[-1]


def same_edge_fix(d: np.ndarray, a: gpd.GeoDataFrame, s_edge, s_off, s_t) -> np.ndarray:
    """If an address shares an edge with the school, walk along that edge directly."""
    same = a.edge.to_numpy() == s_edge
    direct = a.off.to_numpy() + s_off + np.abs(a.t.to_numpy() - s_t)
    return np.where(same, np.minimum(d, direct), d)


def band(d: np.ndarray) -> pd.Categorical:
    edges = [-np.inf, *BANDS_M, np.inf]
    return pd.cut(d, bins=edges, labels=BAND_LABELS, right=True)


def nearest_kinds(address_id, zone_id, nearest_id, zoned_ids) -> np.ndarray:
    """Classify each (address, zone) row by what its nearest school is to that address.
    Zones overlap, so the nearest school may be another one whose zone covers the address."""
    address_id, zone_id, nearest_id = (np.asarray(x) for x in (address_id, zone_id, nearest_id))
    pairs = set(zip(address_id.tolist(), zone_id.tolist()))
    covered = np.fromiter(((i, s) in pairs for i, s in zip(address_id.tolist(), nearest_id.tolist())), bool,
                          len(address_id))
    return np.select(
        [nearest_id == zone_id, covered, ~np.isin(nearest_id, list(zoned_ids))],
        ["zoned school", "overlapping zone", "open"], default="other zone")


def zoned_school_ids(schools: pd.DataFrame) -> set:
    """Schools (index: school number) that have a home zone: those with an enrolment scheme
    in the Schools Directory, and any school whose zone this project loads (Nga Iwi School
    has a zone in the Ministry's file but no scheme in the directory)."""
    return set(schools.index[schools.zoned | schools.in_mvp])


def run() -> None:
    zones = gpd.read_file(INTERIM / "zones.gpkg")
    schools = gpd.read_file(INTERIM / "schools.gpkg")
    addr = gpd.read_parquet(latest("linz_addresses/*/addresses_aoi.parquet")).to_crs(CRS)
    addr = addr[addr.address_lifecycle.eq("Current")]

    # Addresses in an MVP zone (a few lie in two overlapping zones: keep both rows).
    a = gpd.sjoin(addr[["address_id", "geometry"]], zones[["SchoolID", "geometry"]], predicate="within", how="inner")
    a = a.rename(columns={"index_right": "zone_idx"}).reset_index(drop=True)  # unique row ids
    boundaries = zones.set_index("SchoolID").boundary
    if boundaries.isna().any():  # a GeometryCollection has none, and every distance to it is NaN
        sys.exit("a zone has no boundary: run schoolwalk.zones again")
    a["near_boundary"] = [p.distance(boundaries[s]) < BOUNDARY_M for p, s in zip(a.geometry, a.SchoolID)]
    print(f"addresses in MVP zones: {len(a):,} rows, {a.address_id.nunique():,} addresses")

    net, _ = network.load(latest("osm/*/walk.graphml"))
    print(f"network: {net.n_real:,} nodes, {len(net.edges):,} edges")
    att = network.attach(net, a.geometry)
    a = a.join(att.drop(columns="geometry"))
    s_att = network.attach(net, schools.geometry)

    # Nearest school: one multi-source search from every school's virtual node.
    g = network.with_sources(net, s_att)
    src = np.arange(net.n_real, net.n_real + len(schools))
    D, _, origin = dijkstra(g, directed=False, indices=src, min_only=True, return_predecessors=True)
    du = a.t.to_numpy() + D[a.u.to_numpy()]
    dv = (a.L - a.t).to_numpy() + D[a.v.to_numpy()]
    pick_u = du <= dv
    a["d_nearest"] = a.off.to_numpy() + np.where(pick_u, du, dv)
    o = np.where(pick_u, origin[a.u.to_numpy()], origin[a.v.to_numpy()])
    a["nearest_id"] = np.where(o >= 0, schools.School_Id.to_numpy()[np.clip(o - net.n_real, 0, None)], -1)
    # A school on the address's own edge is reached along that edge, not round by a node.
    se = pd.DataFrame({"edge": s_att.edge.to_numpy(), "s_off": s_att.off.to_numpy(), "s_t": s_att.t.to_numpy(),
                       "sid": schools.School_Id.to_numpy()})
    m = a[["edge", "off", "t"]].reset_index(names="row").merge(se, on="edge")
    m["direct"] = m.off + m.s_off + (m.t - m.s_t).abs()
    m = m.sort_values("direct").drop_duplicates("row").set_index("row")
    m = m[m.direct < a.d_nearest.loc[m.index]]
    a.loc[m.index, "d_nearest"] = m.direct
    a.loc[m.index, "nearest_id"] = m.sid

    # Zoned school: one bounded search per school.
    a["d_zoned"] = np.nan
    sid = schools.set_index("School_Id")
    s_att.index = schools.School_Id.to_numpy()
    for k, (school, rows) in enumerate(a.groupby("SchoolID").groups.items(), 1):
        sa = s_att.loc[[school]]
        gk = network.with_sources(net, sa)
        Dk = dijkstra(gk, directed=False, indices=net.n_real, limit=LIMIT_M)
        sub = a.loc[rows]
        d = network.point_distance(sub, Dk)
        d = same_edge_fix(d, sub, sa.edge.iloc[0], sa.off.iloc[0], sa.t.iloc[0])
        a.loc[rows, "d_zoned"] = d
        if k % 50 == 0:
            print(f"  zoned distances: {k}/{len(zones)} schools")

    zoned_ids = zoned_school_ids(sid)
    a["nearest_kind"] = nearest_kinds(a.address_id, a.SchoolID, a.nearest_id, zoned_ids)
    a["d_straight"] = a.geometry.distance(gpd.GeoSeries(sid.geometry.reindex(a.SchoolID).to_numpy(), crs=CRS, index=a.index))
    a["band"] = band(a.d_zoned.to_numpy())
    a["far_from_street"] = a.off > OFF_MAX_M
    a.loc[~np.isfinite(a.d_zoned), "band"] = np.nan

    PROCESSED.mkdir(parents=True, exist_ok=True)
    keep = ["address_id", "SchoolID", "d_zoned", "d_nearest", "nearest_id", "nearest_kind", "d_straight",
            "band", "near_boundary", "far_from_street", "off", "geometry"]
    out = a[keep]
    out.to_parquet(PROCESSED / "address_distances.parquet")
    unreached = (~np.isfinite(out.d_zoned)).sum()
    print(f"wrote {len(out):,} rows; {unreached:,} not reached within {LIMIT_M / 1000:.0f} km")


if __name__ == "__main__":
    run()
