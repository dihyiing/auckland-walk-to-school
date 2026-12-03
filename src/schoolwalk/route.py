"""The walk itself: which streets children would use to reach their guaranteed school,
and where those routes cross busy roads without a mapped crossing.

Usage:
  uv run python -m schoolwalk.route   # writes outputs/route_*.csv, outputs/route_*.png

Each address is routed along its shortest walk to its guaranteed school (where zones
overlap, the nearer one), weighted by estimated children. On each school's
shortest-path tree we accumulate:
  - children per street segment (flow);
  - busy-road crossings: the route passes through a node touching a busy road while
    arriving and leaving on non-busy edges, i.e. it crosses that road there;
  - whether that crossing is protected: an OSM crossing (other than unmarked or
    informal) or traffic signals within PROTECT_M;
  - metres walked along busy roads.

Busy road: an arterial (trunk, primary, secondary or tertiary) with a school-time
speed limit of 50 km/h or more, or any road at 70 km/h or more. School-time speed is
the lowest current limit in the National Speed Limit Register, so variable school
zones count at their lower value; where no zone covers a road, OSM maxspeed, then
50 km/h, is assumed.

Limits: shortest paths only (real routes vary); OSM footpath and crossing tagging is
incomplete, so "unprotected" means "no crossing mapped" and needs checking on the ground.
"""

from __future__ import annotations

import re

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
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
UNPROTECTED_CROSSING = {"no", "unmarked", "informal"}


def kmh(x) -> float:
    m = re.search(r"\d+", str(x)) if x is not None else None
    return float(m.group()) if m else np.nan


def edge_speeds(e: gpd.GeoDataFrame) -> np.ndarray:
    z = gpd.read_parquet(latest("nzta_nslr/*/speed_zones_aoi.parquet")).to_crs(CRS)
    now = pd.Timestamp.now(tz="UTC")
    eff = pd.to_datetime(z.whenEffective, unit="ms", utc=True)
    ineff = pd.to_datetime(z.whenIneffective, unit="ms", utc=True)
    z = z[(eff <= now) & (ineff.isna() | (ineff > now))].copy()
    z["school_time_kmh"] = np.fmin(z.speedLimitZoneMinValue.map(kmh), z.speedLimitZoneValue.map(kmh))
    mid = gpd.GeoDataFrame(geometry=e.geometry.interpolate(0.5, normalized=True), crs=CRS, index=e.index)
    j = gpd.sjoin(mid, z[["school_time_kmh", "geometry"]], predicate="within", how="left")
    nslr = j.groupby(level=0).school_time_kmh.min().reindex(e.index)
    speed = nslr.fillna(e.maxspeed.map(kmh)).fillna(50.0).to_numpy()
    print(f"speed: NSLR covers {nslr.notna().mean():.0%} of edges")
    return speed


def crossing_protection(nodes: gpd.GeoDataFrame) -> np.ndarray:
    """Nodes within PROTECT_M of a mapped crossing (node or way) or traffic signals."""
    prot = np.zeros(len(nodes), bool)
    c = gpd.read_parquet(latest("osm/*/crossings.parquet")).to_crs(CRS)
    ok = c[(c.highway == "traffic_signals") | ~c.crossing.fillna("").isin(UNPROTECTED_CROSSING)]
    layers = [ok]
    ways = sorted(RAW.glob("osm/*/crossing_ways.parquet"))
    if ways:
        w = gpd.read_parquet(ways[-1]).to_crs(CRS)
        layers.append(w[~w.crossing.fillna("").isin(UNPROTECTED_CROSSING)])
    radius = [PROTECT_M] * len(layers)
    at = sorted(RAW.glob("at_roading/*/at_crossing_assets.parquet"))
    if at:  # Auckland Transport: signs stand on the footpath, intersections at their centre
        layers.append(gpd.read_parquet(at[-1]).to_crs(CRS))
        radius.append(AT_PROTECT_M)
    for lay, r in zip(layers, radius):
        d = lay.sindex.nearest(nodes.geometry, return_all=False, return_distance=True, max_distance=r)
        prot[d[0][0]] = True
    return prot


def run() -> None:
    zones = gpd.read_file(INTERIM / "zones.gpkg")
    schools = gpd.read_file(INTERIM / "schools.gpkg").set_index("School_Id")
    a = gpd.read_parquet(PROCESSED / "address_distances.parquet")
    a = a[np.isfinite(a.d_zoned) & ~a.far_from_street]
    a = a.sort_values("d_zoned").drop_duplicates("address_id")  # nearest guaranteed school
    w = children_per_address()
    a = a.merge(w[["address_id", "sa1", "w_kids"]], on="address_id", how="left")
    a["w_kids"] = a.w_kids.fillna(0)
    a = gpd.GeoDataFrame(a, geometry="geometry", crs=CRS)

    net, nodes = network.load(latest("osm/*/walk.graphml"))
    E = net.all_edges
    road = ~E.highway.isin(NOT_ROAD)
    speed = edge_speeds(E.reset_index())
    busy_e = road.to_numpy() & ((E.highway.isin(ARTERIAL).to_numpy() & (speed >= 50)) | (speed >= 70))
    eid = {k: i for i, k in enumerate(E.index)}
    elen = E.length.to_numpy()
    n = net.n_real
    busy_inc = np.zeros(n, bool)
    ea, eb = E.index.get_level_values(0).to_numpy(), E.index.get_level_values(1).to_numpy()
    busy_inc[ea[busy_e]] = True
    busy_inc[eb[busy_e]] = True
    nodes = nodes.reset_index(drop=True).to_crs(CRS)
    protected = crossing_protection(nodes)
    print(f"busy edges: {busy_e.sum():,}; nodes on busy roads: {busy_inc.sum():,}; "
          f"near a mapped crossing, signals or school patrol: {(busy_inc & protected).sum():,}")

    def ebusy(x, y) -> bool:
        return bool(busy_e[eid[(min(x, y), max(x, y))]])

    att = network.attach(net, a.geometry)
    a = a.drop(columns=["off"]).join(att.drop(columns="geometry"))
    s_att = network.attach(net, schools.geometry)
    s_att.index = schools.index

    flow_e = np.zeros(len(E))
    cross_kids = np.zeros(n)  # children crossing a busy road at the node, all schools
    cross_schools: dict[int, set] = {}
    rows = []
    for school, sub in a.groupby("SchoolID"):
        sa = s_att.loc[[school]]
        g = network.with_sources(net, sa)
        lim = float(sub.d_zoned.max()) + 500
        D, P = dijkstra(g, directed=False, indices=n, limit=lim, return_predecessors=True)
        D, P = D[:n], P[:n]
        du = sub.t.to_numpy() + D[sub.u.to_numpy()]
        dv = (sub.L - sub.t).to_numpy() + D[sub.v.to_numpy()]
        end = np.where(du <= dv, sub.u.to_numpy(), sub.v.to_numpy())
        entry_busy = busy_e[[eid[(min(x, y), max(x, y))] for x, y in zip(sub.u, sub.v)]]
        wk = sub.w_kids.to_numpy()

        reach = np.flatnonzero(np.isfinite(D))
        out_busy = np.zeros(n, bool)  # is the edge from a node toward the school busy?
        for x in reach:
            p = P[x]
            if 0 <= p < n:
                out_busy[x] = ebusy(x, p)

        # Outward pass (school first): crossings and busy metres from each node to school.
        order = reach[np.argsort(D[reach])]
        cross_to = np.zeros(n, np.int16)  # unprotected busy crossings between node and school
        busy_m = np.zeros(n)
        for x in order:
            p = P[x]
            if not 0 <= p < n:
                continue
            k = eid[(min(x, p), max(x, p))]
            c = busy_inc[p] and not busy_e[k] and not out_busy[p] and not protected[p]
            cross_to[x] = cross_to[p] + c
            busy_m[x] = busy_m[p] + (elen[k] if busy_e[k] else 0.0)
        at_end = busy_inc[end] & ~entry_busy & ~out_busy[end] & ~protected[end]
        n_cross = cross_to[end] + at_end
        b_m = busy_m[end]

        # Inward pass (farthest first): children per segment and per crossing.
        inflow = np.bincount(end, weights=wk, minlength=n)
        nonbusy_in = np.bincount(end[~entry_busy], weights=wk[~entry_busy], minlength=n)
        flow = inflow.copy()
        for x in order[::-1]:
            p = P[x]
            if busy_inc[x] and not out_busy[x] and nonbusy_in[x] > 0:
                cross_kids[x] += nonbusy_in[x]
                cross_schools.setdefault(int(x), set()).add(int(school))
            if not 0 <= p < n:
                continue
            k = eid[(min(x, p), max(x, p))]
            flow_e[k] += flow[x]
            flow[p] += flow[x]
            if not busy_e[k]:
                nonbusy_in[p] += flow[x]

        k = max(wk.sum(), 1e-9)
        rows.append({
            "SchoolID": school,
            "children_est": wk.sum(),
            "kids_share_unprotected_busy_crossing": wk[n_cross > 0].sum() / k,
            "kids_share_any_busy_road": wk[(n_cross > 0) | (b_m > 0)].sum() / k,
            "median_busy_road_m": float(np.median(b_m)) if len(b_m) else np.nan,
            "nzdep_mean": np.average(sub.sa1.map(nzdep()).fillna(5.5), weights=wk + 1e-9),
        })
        a.loc[sub.index, "n_unprot_cross"] = n_cross
        a.loc[sub.index, "busy_m"] = b_m

    s = pd.DataFrame(rows).set_index("SchoolID")
    s = zones.set_index("SchoolID")[["Org_Name"]].join(s)
    OUTPUTS.mkdir(exist_ok=True)
    s.round(3).to_csv(OUTPUTS / "route_by_zone.csv")

    # Crossing hotspots: busy-road crossing points used by the most children.
    crashes = gpd.read_parquet(latest("nzta_cas/*/ped_cycle_crashes_aoi.parquet")).to_crs(CRS)
    hot = np.flatnonzero(cross_kids > 0)
    h = gpd.GeoDataFrame({"node": hot, "children_est": cross_kids[hot], "protected": protected[hot]},
                         geometry=nodes.geometry.to_numpy()[hot], crs=CRS)
    # Road names at each busy node; unnamed busy edges borrow a name from any edge at the node.
    roads: dict[int, set] = {}
    named: dict[int, set] = {}
    for i, k in enumerate(E.index):
        nm = E.name.iloc[i]
        if isinstance(nm, str) and road.iloc[i]:
            for x in k:
                named.setdefault(x, set()).add(nm)
                if busy_e[i]:
                    roads.setdefault(x, set()).add(nm)
    h["busy_road"] = [", ".join(sorted(roads.get(x) or named.get(x) or {"unnamed"})) for x in hot]
    h["schools"] = [set(cross_schools.get(int(x), [])) for x in hot]
    h = h[~h.protected]
    # One crossing point can be several graph nodes (divided roads, slip lanes, wide
    # intersections): merge nodes within CLUSTER_M. Children: the largest node count, so a
    # walk through two nodes of the same crossing is not counted twice.
    blobs = gpd.GeoDataFrame(geometry=list(h.buffer(CLUSTER_M / 2).union_all().geoms), crs=CRS)
    h["cluster"] = gpd.sjoin(h[["geometry"]], blobs, predicate="within").index_right.reindex(h.index)
    h = h.sort_values("children_est", ascending=False)
    c = h.groupby("cluster").agg(
        children_est=("children_est", "max"), nodes=("node", "size"),
        busy_road=("busy_road", lambda x: ", ".join(sorted(set(", ".join(x).split(", "))))),
        schools=("schools", lambda x: set().union(*x)), top_node=("node", "first"))
    c = gpd.GeoDataFrame(c, geometry=nodes.geometry.to_numpy()[c.top_node.to_numpy()], crs=CRS)
    hull = gpd.GeoDataFrame(geometry=h.dissolve("cluster").buffer(CRASH_M).reindex(c.index).rename_axis(None), crs=CRS)
    cj = gpd.sjoin(crashes[["geometry"]], hull, predicate="within")
    c["ped_cycle_crashes_30m"] = cj.groupby("index_right").size().reindex(c.index).fillna(0).astype(int)
    c["schools"] = [", ".join(schools.Org_Name.reindex(sorted(x))) for x in c.schools]
    # Evidence: mappers recorded an unmarked crossing here, or nothing is mapped at all.
    c["osm_evidence"] = "nothing mapped"
    cw = sorted(RAW.glob("osm/*/crossing_ways.parquet"))
    unm = [x[x.crossing.fillna("").isin(UNPROTECTED_CROSSING)] for x in
           [gpd.read_parquet(latest("osm/*/crossings.parquet")).to_crs(CRS)]
           + ([gpd.read_parquet(cw[-1]).to_crs(CRS)] if cw else [])]
    for u in unm:
        d = u.sindex.nearest(c.geometry, return_all=False, return_distance=True, max_distance=PROTECT_M)
        c.iloc[d[0][0], c.columns.get_loc("osm_evidence")] = "unmarked crossing mapped"
    h = c.sort_values("children_est", ascending=False).reset_index(drop=True)
    ll = h.to_crs(4326).geometry
    h["lat"], h["lon"] = ll.y.round(5), ll.x.round(5)
    h.drop(columns=["geometry", "top_node"]).head(200).round({"children_est": 1}).to_csv(OUTPUTS / "route_unprotected_crossings.csv", index=False)

    k = a.w_kids.sum()
    a["nzdep"] = a.sa1.map(nzdep())
    q = pd.cut(a.nzdep, [0, 2, 4, 6, 8, 10], labels=["1-2", "3-4", "5-6", "7-8", "9-10"])
    by_dep = a.groupby(q, observed=True).apply(
        lambda x: x.w_kids[x.n_unprot_cross > 0].sum() / max(x.w_kids.sum(), 1e-9))
    print(f"children with >=1 unprotected busy-road crossing: {a.w_kids[a.n_unprot_cross > 0].sum() / k:.1%}")
    print("by NZDep2023 decile group:", by_dep.round(3).to_dict())
    print(f"unprotected crossing points used by >=20 children: {(h.children_est >= 20).sum()}")
    pd.Series(by_dep.round(3)).to_json(OUTPUTS / "route_by_nzdep.json")
    zs = pd.read_csv(OUTPUTS / "zone_summary.csv", index_col=0)
    urban = zones[zones.SchoolID.map(zs.urban_rural).eq("Major urban area")].total_bounds
    figure(E, flow_e, busy_e, h, urban)


def figure(E, flow_e, busy_e, h, bounds) -> None:
    g = gpd.GeoDataFrame({"flow": flow_e, "busy": busy_e}, geometry=E.geometry.to_numpy(), crs=CRS)
    g = g[g.flow >= 5]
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
    fig.text(0.01, 0.01, "Line width: estimated children walking each segment on their shortest route. "
             "Data: MoE, LINZ, Stats NZ, NZTA NSLR, © OpenStreetMap contributors.", fontsize=6)
    fig.savefig(OUTPUTS / "route_flows_urban.png", dpi=220, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    run()
