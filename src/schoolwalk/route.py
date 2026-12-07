"""The walk itself: which streets children would use to reach their guaranteed school,
and where those routes cross busy roads without a mapped crossing.

Usage:
  uv run python -m schoolwalk.route               # writes outputs/route_*.csv, outputs/route_*.png
  uv run python -m schoolwalk.route sensitivity   # writes outputs/route_sensitivity.json

Each address is routed along its shortest walk to its guaranteed school (where zones
overlap, the nearer one), weighted by estimated children. On each school's
shortest-path tree we accumulate:
  - children per street segment (flow);
  - busy-road crossings: the route passes through a node, arriving and leaving on
    non-busy edges, and the busy road runs through between them: at least one busy
    edge lies on each side of the walker's path. Passing the end of a busy road,
    joining a road where its limit changes, or walking beside a busy road on a
    footpath is not a crossing;
  - whether that crossing is protected: a marked OSM crossing or traffic signals on
    a busy road within PROTECT_M, or an Auckland Transport school patrol, kea crossing
    or signal-controlled intersection within AT_PROTECT_M;
  - metres walked along busy roads.

Busy road: an arterial (trunk, primary, secondary or tertiary) with a school-time
speed limit of 50 km/h or more, or any other public road at 70 km/h or more (not
service roads and driveways, whose register speed is an artefact of the zone
polygons). School-time speed is the lowest current limit in the National Speed
Limit Register, so variable school zones count at their lower value; where no zone
covers a road, OSM maxspeed, then 50 km/h, is assumed.

Limits: shortest paths only (real routes vary); the network is street centrelines,
so a child who walks along a busy road and has to change sides is not seen, nor is a
crossing at a roundabout or at the mouth of a busy road that ends; a walk that
arrives or leaves along a busy road and crosses another one at that junction is not
counted either (the "along another" sensitivity variant counts it); OSM crossing
tagging is incomplete,
so "unprotected" means "no marked crossing mapped" and needs checking on the ground.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import shapely
from scipy.sparse.csgraph import dijkstra

from . import network
from .distances import latest
from .paths import CRS, INTERIM, OUTPUTS, PROCESSED, RAW
from .summary import children_per_address, nzdep

ARTERIAL = {"trunk", "trunk_link", "primary", "primary_link", "secondary", "secondary_link",
            "tertiary", "tertiary_link"}
NOT_ROAD = {"footway", "path", "pedestrian", "steps", "cycleway", "track", "bridleway", "corridor"}
PROTECT_M = 20
AT_PROTECT_M = 30
CRASH_M = 30
CLUSTER_M = 30  # graph nodes this close count as one crossing point
MIN_FLOW = 20  # street segments drawn on the flow map: no finer than the hotspot list
SERVICE = {"service"}
UNPROTECTED_CROSSING = {"no", "unmarked", "informal"}
# A crossing mapped with no type, or only as a refuge island: not counted as protection,
# unless its crossing_ref or crossing:markings tag says it is marked.
UNKNOWN_CROSSING = {"", "island"}
MARKED_REF = {"zebra", "pelican", "puffin", "toucan", "pegasus", "tiger"}
TAU = 2 * np.pi


def kmh(x) -> float:
    m = re.search(r"\d+", str(x)) if x is not None else None
    return float(m.group()) if m else np.nan


def edge_speeds(e: gpd.GeoDataFrame, school_time: bool = True) -> np.ndarray:
    src = latest("nzta_nslr/*/speed_zones_aoi.parquet")
    z = gpd.read_parquet(src).to_crs(CRS)
    # Limits in force at the end of the day the register was fetched, so that a later
    # run on the same files gives the same answer.
    now = pd.Timestamp(src.parent.name, tz="UTC") + pd.Timedelta(days=1)
    eff = pd.to_datetime(z.whenEffective, unit="ms", utc=True)
    ineff = pd.to_datetime(z.whenIneffective, unit="ms", utc=True)
    z = z[(eff <= now) & (ineff.isna() | (ineff > now))].reset_index(drop=True)
    z["school_time_kmh"] = z.speedLimitZoneValue.map(kmh)
    if school_time:  # a variable school zone counts at its lower value
        z["school_time_kmh"] = np.fmin(z.speedLimitZoneMinValue.map(kmh), z.school_time_kmh)
    mid = gpd.GeoDataFrame(geometry=e.geometry.interpolate(0.5, normalized=True), crs=CRS, index=e.index)
    j = gpd.sjoin(mid, z[["school_time_kmh", "geometry"]], predicate="within", how="left")
    nslr = j.groupby(level=0).school_time_kmh.min()
    # Zone polygons overlap near junctions. Where the zones at an edge's midpoint
    # disagree, the edge takes the zone that covers most of its length. Most such edges
    # lie wholly inside both zones (a school zone drawn over the street's own zone): the
    # covers are then equal, and the lower limit counts. Covers are compared to the
    # millimetre, so that rounding in the geometry cannot decide which zone wins.
    amb = j[j.index.isin(nslr.index[j.groupby(level=0).school_time_kmh.nunique() > 1])]
    if len(amb):
        cover = gpd.GeoSeries(e.geometry.loc[amb.index].to_numpy()).intersection(
            gpd.GeoSeries(z.geometry.to_numpy()[amb.index_right.astype(int).to_numpy()]).make_valid()).length.to_numpy()
        best = (amb.assign(cover=cover.round(3))
                .sort_values(["cover", "school_time_kmh"], ascending=[True, False], kind="stable")
                .groupby(level=0).school_time_kmh.last())
        nslr.loc[best.index] = best
    nslr = nslr.reindex(e.index)
    speed = nslr.fillna(e.maxspeed.map(kmh)).fillna(50.0).to_numpy()
    print(f"speed: NSLR covers {nslr.notna().mean():.0%} of edges")
    return speed


def busy_edges(E: gpd.GeoDataFrame, speed: np.ndarray, arterials=ARTERIAL, fast_kmh: float = 70) -> np.ndarray:
    road = ~E.highway.isin(NOT_ROAD).to_numpy()
    arterial = E.highway.isin(arterials).to_numpy() & (speed >= 50)
    fast = ~E.highway.isin(SERVICE).to_numpy() & (speed >= fast_kmh)
    return road & (arterial | fast)


def osm_crossing_class(lay: pd.DataFrame) -> np.ndarray:
    """'marked' (marked or signalled), 'unmarked' or 'unknown' for each OSM crossing node or
    way, from its crossing tag and, where that gives no type, crossing_ref and crossing:markings."""
    def tag(c):
        return (lay[c] if c in lay.columns else pd.Series(None, index=lay.index, dtype=object)).fillna("").astype(str)

    crossing, ref, markings = tag("crossing"), tag("crossing_ref"), tag("crossing:markings")
    marked_by_other_tags = ref.isin(MARKED_REF) | ~markings.isin({"", "no"})
    return np.select(
        [crossing.isin(UNPROTECTED_CROSSING) | markings.eq("no"),
         crossing.isin(UNKNOWN_CROSSING) & ~marked_by_other_tags],
        ["unmarked", "unknown"], default="marked")


def on_busy_road(lay: gpd.GeoDataFrame, busy: gpd.GeoSeries, tol: float) -> gpd.GeoDataFrame:
    """The rows of lay (crossing nodes or ways) that lie within tol metres of a busy road."""
    hit = busy.sindex.nearest(lay.geometry, return_all=False, max_distance=tol)
    return lay.iloc[np.unique(hit[0])]


NODE_ON_ROAD_M, WAY_ON_ROAD_M = 5, 1  # how close a crossing node, or way, must be to count as on a road


def crossing_protection(nodes: gpd.GeoDataFrame, busy: gpd.GeoSeries, protect_m: float = PROTECT_M,
                        untyped_counts: bool = False, on_busy_only: bool = True,
                        at_m: float = AT_PROTECT_M) -> np.ndarray:
    """Nodes within PROTECT_M of a marked crossing (node or way) or traffic signals that
    lie on a busy road, or within AT_PROTECT_M of an Auckland Transport crossing asset.
    A crossing over a side street does not protect the busy road beside it."""
    prot = np.zeros(len(nodes), bool)

    def on_busy(lay, tol):
        return on_busy_road(lay, busy, tol) if on_busy_only else lay

    protects = {"marked", "unknown"} if untyped_counts else {"marked"}
    c = gpd.read_parquet(latest("osm/*/crossings.parquet")).to_crs(CRS)
    layers = [on_busy(c[(c.highway == "traffic_signals") | np.isin(osm_crossing_class(c), list(protects))], NODE_ON_ROAD_M)]
    ways = sorted(RAW.glob("osm/*/crossing_ways.parquet"))
    if ways:
        w = gpd.read_parquet(ways[-1]).to_crs(CRS)
        layers.append(on_busy(w[np.isin(osm_crossing_class(w), list(protects))], WAY_ON_ROAD_M))
    radius = [protect_m] * len(layers)
    at = sorted(RAW.glob("at_roading/*/at_crossing_assets.parquet"))
    if at:  # Auckland Transport: signs stand on the footpath, intersections at their centre
        layers.append(gpd.read_parquet(at[-1]).to_crs(CRS))
        radius.append(at_m)
    for lay, r in zip(layers, radius):
        if len(lay):
            d = lay.sindex.nearest(nodes.geometry, return_all=False, return_distance=True, max_distance=r)
            prot[d[0][0]] = True
    return prot


@dataclass
class Roads:
    """What tracing a walk needs to know about every edge (row of Net.all_edges) and node."""
    busy_e: np.ndarray  # per edge
    protected: np.ndarray  # per node
    eu: np.ndarray  # per edge: its u and v nodes, and its length
    ev: np.ndarray
    elen: np.ndarray
    ang_u: np.ndarray  # per edge: heading on leaving u, and on leaving v
    ang_v: np.ndarray
    busy_ang: dict  # node -> headings of its busy edges, for nodes with two or more
    through: np.ndarray  # per node: two or more busy edges meet here
    along_busy: bool = False  # also count crossing one busy road while walking along another


def roads(E: gpd.GeoDataFrame, busy_e: np.ndarray, protected: np.ndarray, along_busy: bool = False) -> Roads:
    g = E.geometry.to_numpy()
    xy = [shapely.get_coordinates(shapely.get_point(g, i)) for i in (0, 1, -1, -2)]
    ang_u = np.arctan2(xy[1][:, 1] - xy[0][:, 1], xy[1][:, 0] - xy[0][:, 0])
    ang_v = np.arctan2(xy[3][:, 1] - xy[2][:, 1], xy[3][:, 0] - xy[2][:, 0])
    eu, ev = E.u.to_numpy(), E.v.to_numpy()
    at: dict[int, list] = {}
    for k in np.flatnonzero(busy_e):
        at.setdefault(int(eu[k]), []).append(ang_u[k])
        at.setdefault(int(ev[k]), []).append(ang_v[k])
    busy_ang = {x: np.array(v) for x, v in at.items() if len(v) >= 2}
    through = np.zeros(len(protected), bool)
    through[list(busy_ang)] = True
    return Roads(busy_e=busy_e, protected=protected, eu=eu, ev=ev, elen=E.geometry.length.to_numpy(),
                 ang_u=ang_u, ang_v=ang_v, busy_ang=busy_ang, through=through, along_busy=along_busy)


def crosses(R: Roads, x: int, a_in: float, a_out: float) -> bool:
    """Does a walk through node x, arriving on heading a_in and leaving on a_out (both
    as seen from x), have busy edges on both sides of it?"""
    b = R.busy_ang.get(int(x))
    if b is None:
        return False
    if R.along_busy:  # the busy edges the walk itself uses are walked along, not crossed
        b = b[(b != a_in) & (b != a_out)]
    inside = int((((b - a_in) % TAU) < ((a_out - a_in) % TAU)).sum())
    return 0 < inside < len(b)


def trace(net: network.Net, R: Roads, sa: gpd.GeoDataFrame, sub: pd.DataFrame, lim: float,
          flow_e: np.ndarray, cross_kids: np.ndarray):
    """Trace every address in `sub` (attached, with w_kids) to the school attached as `sa`.

    Returns per address the unprotected busy-road crossings and the busy-road metres
    on its walk, and the set of nodes where any of these walks crosses a busy road.
    Adds children per edge to flow_e and children per crossing node (protected or
    not) to cross_kids.
    """
    n = net.n_real
    g = network.with_sources(net, sa)
    D, P = dijkstra(g, directed=False, indices=n, limit=lim, return_predecessors=True)
    D, P = D[:n], P[:n]
    s_eid = int(sa.eid.iloc[0])
    s_near_u = bool(sa.t.iloc[0] <= sa.L.iloc[0] - sa.t.iloc[0])
    su, sv = sub.u.to_numpy(), sub.v.to_numpy()
    end_u = sub.t.to_numpy() + D[su] <= (sub.L - sub.t).to_numpy() + D[sv]
    end = np.where(end_u, su, sv)
    in_eid = sub.eid.to_numpy()
    in_ang = np.where(end_u, R.ang_u[in_eid], R.ang_v[in_eid])
    entry_busy = R.busy_e[in_eid]
    wk = sub.w_kids.to_numpy()

    def heading(k: int, x: int) -> float:  # of tree edge k as seen from its end x
        return R.ang_u[k] if R.eu[k] == x else R.ang_v[k]

    # The edge each node leaves on toward the school; next to the school, the school's own edge.
    reach = np.flatnonzero(np.isfinite(D))
    out_eid = np.full(n, -1)
    out_ang = np.zeros(n)
    out_busy = np.zeros(n, bool)
    for x in reach:
        p = P[x]
        if 0 <= p < n:
            k = net.pair_eid[(min(x, p), max(x, p))]
            out_ang[x] = heading(k, x)
        else:
            k = s_eid
            at_u = s_near_u if R.eu[k] == R.ev[k] else R.eu[k] == x
            out_ang[x] = R.ang_u[k] if at_u else R.ang_v[k]
        out_eid[x] = k
        out_busy[x] = R.busy_e[k]

    def crossing(x: int, a_in: float) -> bool:
        return (R.along_busy or not out_busy[x]) and crosses(R, x, a_in, out_ang[x])

    # Outward pass (school first): crossings and busy metres from each node to school.
    order = reach[np.argsort(D[reach])]
    cross_to = np.zeros(n, np.int32)  # unprotected busy crossings between node and school
    busy_m = np.zeros(n)
    for x in order:
        p = P[x]
        if not 0 <= p < n:
            continue
        k = out_eid[x]
        busy = R.busy_e[k]
        c = (R.along_busy or not busy) and R.through[p] and not R.protected[p] and crossing(p, heading(k, p))
        cross_to[x] = cross_to[p] + c
        busy_m[x] = busy_m[p] + (R.elen[k] if busy else 0.0)
    # The first node of each walk, reached from the address's own edge.
    first = np.zeros(len(sub), bool)
    for i in np.flatnonzero(R.through[end] & (~entry_busy | R.along_busy)):
        first[i] = crossing(end[i], in_ang[i])
    n_cross = cross_to[end] + (first & ~R.protected[end])

    # Inward pass (farthest first): children per segment and per crossing.
    touched = set(end[first].tolist())
    np.add.at(cross_kids, end[first], wk[first])
    flow = np.bincount(end, weights=wk, minlength=n)
    for x in order[::-1]:
        p = P[x]
        if not 0 <= p < n or flow[x] == 0:
            continue
        k = out_eid[x]
        flow_e[k] += flow[x]
        flow[p] += flow[x]
        if (R.along_busy or not R.busy_e[k]) and R.through[p] and crossing(p, heading(k, p)):
            cross_kids[p] += flow[x]
            touched.add(int(p))
    return n_cross, busy_m[end], touched


def load_inputs():
    """Addresses (one row each, at the nearest guaranteed school) with children, the
    network, its nodes and the attached schools."""
    schools = gpd.read_file(INTERIM / "schools.gpkg").set_index("School_Id")
    a = gpd.read_parquet(PROCESSED / "address_distances.parquet")
    a = a[np.isfinite(a.d_zoned) & ~a.far_from_street]
    a = a.sort_values("d_zoned").drop_duplicates("address_id")  # nearest guaranteed school
    w = children_per_address()
    a = a.merge(w[["address_id", "sa1", "w_kids"]], on="address_id", how="left")
    a["w_kids"] = a.w_kids.fillna(0)
    a["nzdep"] = a.sa1.map(nzdep())
    a = gpd.GeoDataFrame(a, geometry="geometry", crs=CRS)
    net, nodes = network.load(latest("osm/*/walk.graphml"))
    nodes = nodes.reset_index(drop=True).to_crs(CRS)
    att = network.attach(net, a.geometry)
    a = a.drop(columns=["off"]).join(att.drop(columns="geometry"))
    s_att = network.attach(net, schools.geometry)
    s_att.index = schools.index
    return a, net, nodes, schools, s_att


def build_roads(net: network.Net, nodes: gpd.GeoDataFrame, school_time: bool = True, busy: dict | None = None,
                speed: np.ndarray | None = None, along_busy: bool = False, **protection) -> Roads:
    """speed: the edges' speeds for this school_time, if already worked out."""
    E = net.all_edges
    speed = edge_speeds(E, school_time) if speed is None else speed
    busy_e = busy_edges(E, speed, **(busy or {}))
    return roads(E, busy_e, crossing_protection(nodes, E.geometry[busy_e], **protection), along_busy)


def trace_all(a: gpd.GeoDataFrame, net: network.Net, R: Roads, s_att: gpd.GeoDataFrame):
    """Trace every school. Returns per-address crossings and busy metres (aligned with
    a), children per edge, children per crossing node, and the schools using each node."""
    flow_e = np.zeros(len(net.all_edges))
    cross_kids = np.zeros(net.n_real)
    cross_schools: dict[int, set] = {}
    n_cross = pd.Series(0, index=a.index)
    busy_m = pd.Series(0.0, index=a.index)
    for school, sub in a.groupby("SchoolID"):
        nc, bm, touched = trace(net, R, s_att.loc[[school]], sub, float(sub.d_zoned.max()) + 500, flow_e, cross_kids)
        n_cross.loc[sub.index] = nc
        busy_m.loc[sub.index] = bm
        for x in touched:
            cross_schools.setdefault(x, set()).add(int(school))
    return n_cross, busy_m, flow_e, cross_kids, cross_schools


def cluster(h: gpd.GeoDataFrame) -> pd.DataFrame:
    """Merge crossing nodes within CLUSTER_M of each other into one crossing point.

    One crossing point can be several graph nodes (divided roads, slip lanes, wide
    intersections). Children: the largest node count, so a walk through two nodes of the
    same crossing is not counted twice. h needs node, children_est, busy_road, schools
    (a set per row) and point geometry; the result is indexed by cluster and keeps the
    busiest node as top_node.
    """
    blobs = gpd.GeoDataFrame(geometry=list((lambda u: getattr(u, "geoms", [u]))(h.buffer(CLUSTER_M / 2).union_all())), crs=h.crs)
    h = h.assign(cluster=gpd.sjoin(h[["geometry"]], blobs, predicate="within").index_right.reindex(h.index))
    # Ties go to the lower node number, so the point reported does not depend on the sort algorithm.
    h = h.sort_values(["children_est", "node"], ascending=[False, True], kind="stable")
    c = h.groupby("cluster").agg(
        children_est=("children_est", "max"), nodes=("node", "size"),
        busy_road=("busy_road", lambda x: ", ".join(sorted(set(", ".join(x).split(", "))))),
        schools=("schools", lambda x: set().union(*x)), top_node=("node", "first"))
    c["area"] = h.dissolve("cluster").geometry.reindex(c.index)
    return c


def crashes_within(areas: gpd.GeoSeries, crashes: gpd.GeoDataFrame, m: float) -> pd.Series:
    """Crashes within m of each area (a crossing point's nodes), positionally aligned with areas."""
    zone = gpd.GeoDataFrame(geometry=areas.buffer(m).reset_index(drop=True), crs=areas.crs)
    j = gpd.sjoin(crashes[["geometry"]], zone, predicate="within")
    return j.groupby("index_right").size().reindex(zone.index).fillna(0).astype(int)


def osm_evidence(points: gpd.GeoSeries, mapped: list) -> np.ndarray:
    """What mappers recorded within PROTECT_M of each point: an unmarked crossing (which
    wins), a crossing of no stated type, or nothing. mapped: OSM crossing layers on the
    busy roads, no signals."""
    out = np.full(len(points), "nothing mapped", dtype=object)
    for kind, label in [("unknown", "crossing of unknown type mapped"), ("unmarked", "unmarked crossing mapped")]:
        for lay in mapped:
            u = lay[osm_crossing_class(lay) == kind]
            if len(u):
                d = u.sindex.nearest(points, return_all=False, return_distance=True, max_distance=PROTECT_M)
                out[d[0][0]] = label
    return out


def latlon(points: gpd.GeoSeries) -> tuple[pd.Series, pd.Series]:
    """Latitude and longitude to five decimals (about a metre)."""
    ll = points.to_crs(4326)
    return ll.y.round(5), ll.x.round(5)


def run() -> None:
    zones = gpd.read_file(INTERIM / "zones.gpkg")
    a, net, nodes, schools, s_att = load_inputs()
    E = net.all_edges
    R = build_roads(net, nodes)
    busy_e, protected = R.busy_e, R.protected
    print(f"busy edges: {busy_e.sum():,}; nodes a busy road runs through: {R.through.sum():,}; "
          f"near a marked crossing, signals or school patrol: {(R.through & protected).sum():,}")

    a["n_unprot_cross"], a["busy_m"], flow_e, cross_kids, cross_schools = trace_all(a, net, R, s_att)
    rows = []
    for school, sub in a.groupby("SchoolID"):
        wk = sub.w_kids.to_numpy()
        k = max(wk.sum(), 1e-9)
        rows.append({
            "SchoolID": school,
            "children_est": wk.sum(),
            "kids_share_unprotected_busy_crossing": wk[sub.n_unprot_cross > 0].sum() / k,
            "kids_share_any_busy_road": wk[(sub.n_unprot_cross > 0) | (sub.busy_m > 0)].sum() / k,
            "median_busy_road_m": float(np.median(sub.busy_m)) if len(sub) else np.nan,
            "nzdep_mean": np.average(sub.nzdep.fillna(sub.nzdep.mean()), weights=wk + 1e-9),  # as in summary.py
        })
    s = pd.DataFrame(rows).set_index("SchoolID")
    s = zones.set_index("SchoolID")[["Org_Name"]].join(s)
    OUTPUTS.mkdir(exist_ok=True)
    s.round(3).to_csv(OUTPUTS / "route_by_zone.csv")

    # Crossing hotspots: busy-road crossing points used by the most children.
    crashes = gpd.read_parquet(latest("nzta_cas/*/ped_cycle_crashes_aoi.parquet")).to_crs(CRS)
    hot = np.flatnonzero(cross_kids > 0)
    h = gpd.GeoDataFrame({"node": hot, "children_est": cross_kids[hot], "protected": protected[hot]},
                         geometry=nodes.geometry.to_numpy()[hot], crs=CRS)
    # Names of the busy roads at each node.
    roads_at: dict[int, set] = {}
    for k in np.flatnonzero(busy_e):
        nm = E.name.iat[k]
        if isinstance(nm, str):
            for x in (int(R.eu[k]), int(R.ev[k])):
                roads_at.setdefault(x, set()).add(nm)
    h["busy_road"] = [", ".join(sorted(roads_at.get(int(x)) or {"unnamed"})) for x in hot]
    h["schools"] = [set(cross_schools.get(int(x), [])) for x in hot]
    c = cluster(h[~h.protected])
    areas = gpd.GeoSeries(c.pop("area"), crs=CRS).rename_axis(None)
    c = gpd.GeoDataFrame(c, geometry=nodes.geometry.to_numpy()[c.top_node.to_numpy()], crs=CRS)
    c["ped_cycle_crashes_30m"] = crashes_within(areas, crashes, CRASH_M).to_numpy()
    c["schools"] = [", ".join(schools.Org_Name.reindex(sorted(x))) for x in c.schools]
    cw = sorted(RAW.glob("osm/*/crossing_ways.parquet"))
    mapped = [gpd.read_parquet(latest("osm/*/crossings.parquet")).to_crs(CRS)] + (
        [gpd.read_parquet(cw[-1]).to_crs(CRS)] if cw else [])
    mapped[0] = mapped[0][mapped[0].highway != "traffic_signals"]
    # A kerb ramp over the side street says nothing about the busy road: keep what lies on it.
    busy_g = E.geometry[busy_e]
    mapped = [on_busy_road(lay, busy_g, tol) for lay, tol in zip(mapped, (NODE_ON_ROAD_M, WAY_ON_ROAD_M))]
    c["osm_evidence"] = osm_evidence(c.geometry, mapped)
    # Ties go to the lower node number, so the list does not depend on the sort algorithm.
    h = c.sort_values(["children_est", "top_node"], ascending=[False, True], kind="stable").reset_index(drop=True)
    h["lat"], h["lon"] = latlon(h.geometry)
    # Round the children only: a blanket round() would cut lat and lon to one decimal.
    h.drop(columns=["geometry", "top_node"]).head(200).round({"children_est": 1}).to_csv(OUTPUTS / "route_unprotected_crossings.csv", index=False)

    k = a.w_kids.sum()
    q = pd.cut(a.nzdep, [0, 2, 4, 6, 8, 10], labels=["1-2", "3-4", "5-6", "7-8", "9-10"])
    by_dep = a.groupby(q, observed=True).apply(
        lambda x: x.w_kids[x.n_unprot_cross > 0].sum() / max(x.w_kids.sum(), 1e-9))
    over = {
        "children_est": round(float(k)),
        "children_share_unprotected_busy_crossing": round(float(a.w_kids[a.n_unprot_cross > 0].sum() / k), 3),
        "children_est_unprotected_busy_crossing": round(float(a.w_kids[a.n_unprot_cross > 0].sum())),
        "children_share_any_busy_road": round(float(a.w_kids[(a.n_unprot_cross > 0) | (a.busy_m > 0)].sum() / k), 3),
        "unprotected_crossing_points": int(len(h)),
        "unprotected_crossing_points_20_or_more_children": int((h.children_est >= 20).sum()),
        "share_by_nzdep_decile_group": by_dep.round(3).to_dict(),
    }
    print(json.dumps(over, indent=2))
    (OUTPUTS / "route_overview.json").write_text(json.dumps(over, indent=2))
    pd.Series(by_dep.round(3)).to_json(OUTPUTS / "route_by_nzdep.json")
    zs = pd.read_csv(OUTPUTS / "zone_summary.csv", index_col=0)
    urban = zones[zones.SchoolID.map(zs.urban_rural).eq("Major urban area")].total_bounds
    figure(E, flow_e, busy_e, h, urban)


# What the headline share rests on: each variant changes one rule and nothing else.
VARIANTS = {
    "as published": {},
    "protection radius 30 m (OSM crossings)": {"protect_m": 30},
    "protection radius 50 m (OSM crossings)": {"protect_m": 50},
    "crossings of no stated type count as protection": {"untyped_counts": True},
    "a marked crossing on any road nearby counts": {"on_busy_only": False},
    "variable school zones at their permanent limit": {"school_time": False},
    "Auckland Transport assets protect within 50 m": {"at_m": 50},
    "tertiary roads are not arterials": {"busy": {"arterials": ARTERIAL - {"tertiary", "tertiary_link"}}},
    "any public road at 60 km/h or more is busy": {"busy": {"fast_kmh": 60}},
    "crossing one busy road while walking along another also counts": {"along_busy": True},
}


def sensitivity() -> None:
    """Share of children with an unprotected busy-road crossing under each variant."""
    a, net, nodes, _, s_att = load_inputs()
    k = a.w_kids.sum()
    speeds = {st: edge_speeds(net.all_edges, st) for st in (True, False)}  # the slow step: once each
    out = {}
    for name, kw in VARIANTS.items():
        R = build_roads(net, nodes, speed=speeds[kw.get("school_time", True)], **kw)
        n_cross = trace_all(a, net, R, s_att)[0]
        out[name] = round(float(a.w_kids[n_cross > 0].sum() / k), 3)
        print(f"{name}: {out[name]:.1%}", flush=True)
    (OUTPUTS / "route_sensitivity.json").write_text(json.dumps(out, indent=2))


def figure(E, flow_e, busy_e, h, bounds) -> None:
    g = gpd.GeoDataFrame({"flow": flow_e, "busy": busy_e}, geometry=E.geometry.to_numpy(), crs=CRS)
    g = g[g.flow >= MIN_FLOW]
    fig, ax = plt.subplots(figsize=(9, 10))
    g[~g.busy].plot(ax=ax, color="#4575b4", linewidth=0.2 + g[~g.busy].flow / 100)
    g[g.busy].plot(ax=ax, color="#d73027", linewidth=0.2 + g[g.busy].flow / 100)
    xmin, ymin, xmax, ymax = bounds
    top = h.cx[xmin:xmax, ymin:ymax].head(50)
    top.plot(ax=ax, color="black", markersize=6 + top.children_est / 10, marker="o", zorder=5)
    ax.set_xlim(xmin, xmax)
    ax.set_ylim(ymin, ymax)
    ax.set_axis_off()
    ax.set_title("Walks to the guaranteed school: blue quiet streets, red busy roads;\n"
                 "main urban area; black dots: the 50 busiest crossings of busy roads with no crossing mapped", fontsize=10)
    fig.text(0.01, 0.01, f"Line width: estimated children walking each segment on their shortest route ({MIN_FLOW} or more). "
             "Data: MoE, LINZ, Stats NZ, NZTA, Auckland Transport, © OpenStreetMap contributors.", fontsize=6)
    fig.savefig(OUTPUTS / "route_flows_urban.png", dpi=220, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    import sys

    if sys.argv[1:] == ["sensitivity"]:
        sensitivity()
    elif not sys.argv[1:]:
        run()
    else:
        sys.exit(__doc__)
