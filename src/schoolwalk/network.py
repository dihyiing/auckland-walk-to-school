"""Walking network as a sparse graph, with points attached part-way along edges.

A point (address or school) is attached to its nearest walkable edge (u, v): it sits
`off` metres from the street and `t` metres along the edge from u. The network
distance from a point to a node set with known distances D is then

    off + min(t + D[u], (L - t) + D[v])

which avoids snapping to the nearest node, an error of up to half a block.
"""

from __future__ import annotations

from dataclasses import dataclass

import geopandas as gpd
import numpy as np
import osmnx as ox
import pandas as pd
import scipy.sparse as sp
import shapely
from scipy.sparse.csgraph import connected_components
from shapely.geometry import LineString

from .paths import CRS

MIN_COMPONENT_NODES = 200


@dataclass
class Net:
    graph: sp.csr_matrix  # symmetric, metres: the shortest edge between each node pair
    edges: gpd.GeoDataFrame  # attachable edges: u, v (matrix indices), highway, ..., geometry; eid = row in all_edges
    n_real: int  # number of real nodes; virtual nodes follow
    all_edges: gpd.GeoDataFrame | None = None  # every physical edge once, parallel edges and loops included
    pair_eid: dict | None = None  # (a, b) with a < b -> row in all_edges of the shortest edge between them


def load(graphml) -> tuple[Net, gpd.GeoDataFrame]:
    G = ox.load_graphml(graphml)
    G = ox.project_graph(G, to_crs=CRS)
    nodes, edges = ox.graph_to_gdfs(G, nodes=True, edges=True)
    idx = {n: i for i, n in enumerate(nodes.index)}
    cols = ["u", "v", "highway", "maxspeed", "name", "geometry"]
    e = edges.reset_index().reindex(columns=cols).copy()
    for c in ["highway", "maxspeed", "name"]:  # OSMnx keeps lists where ways were merged
        e[c] = e[c].map(lambda x: x if isinstance(x, str) or x is None else
                        (x[0] if isinstance(x, list) and x else (None if pd.isna(x) else str(x))))
    e["u"] = e.u.map(idx)
    e["v"] = e.v.map(idx)
    e["a"], e["b"] = np.minimum(e.u, e.v), np.maximum(e.u, e.v)
    # OSMnx stores every street once per direction: keep each physical edge once.
    # Parallel edges (a crescent that leaves and rejoins the same street) and loops
    # stay, so that the addresses along them attach to their own street.
    e["shape"] = shapely.to_wkb(shapely.normalize(e.geometry.to_numpy()))
    e = e.drop_duplicates(["a", "b", "shape"]).drop(columns="shape").reset_index(drop=True)
    e = gpd.GeoDataFrame(e, crs=CRS)
    e["len_m"] = e.geometry.length
    n = len(nodes)
    # Routing uses the shortest edge between each node pair.
    short = e[e.a != e.b].sort_values("len_m").drop_duplicates(["a", "b"])
    m = sp.coo_matrix((short.len_m.to_numpy(), (short.u.to_numpy(), short.v.to_numpy())), shape=(n, n))
    g = (m + m.T).tocsr()
    pair_eid = dict(zip(zip(short.a.to_numpy().tolist(), short.b.to_numpy().tolist()), short.index.tolist()))
    # Drop small disconnected fragments (paths inside school grounds, private lanes
    # with no mapped link to the street) so that no point is attached to one.
    # Islands such as Waiheke keep their own large component.
    _, comp = connected_components(g, directed=False)
    size = np.bincount(comp)
    att = e[size[comp[e.u.to_numpy()]] >= MIN_COMPONENT_NODES].reset_index(names="eid")
    return Net(graph=g, edges=att, n_real=n, all_edges=e, pair_eid=pair_eid), nodes


def attach(net: Net, points: gpd.GeoSeries) -> gpd.GeoDataFrame:
    """Nearest edge for each point: edge id, distance off the street, distance along the edge from u."""
    pts = points.to_crs(CRS)
    j = net.edges.sindex.nearest(pts, return_all=False, return_distance=True)
    (pi, ei), off = j[0], j[1]
    order = np.argsort(pi)
    ei, off = ei[order], off[order]
    geoms = net.edges.geometry.to_numpy()[ei]
    lines = [g if isinstance(g, LineString) else LineString(g.coords) for g in geoms]
    t = np.array([ln.project(p) for ln, p in zip(lines, pts.to_numpy())])
    L = np.array([ln.length for ln in lines])
    eid = net.edges["eid"].to_numpy()[ei] if "eid" in net.edges.columns else ei
    return gpd.GeoDataFrame(
        {"edge": ei, "eid": eid, "u": net.edges.u.to_numpy()[ei], "v": net.edges.v.to_numpy()[ei],
         "off": off, "t": t, "L": L},
        geometry=pts.to_numpy(), crs=CRS, index=points.index,
    )


def with_sources(net: Net, att: gpd.GeoDataFrame) -> sp.csr_matrix:
    """Graph plus one virtual node per attached source point, joined to both edge ends."""
    k = len(att)
    n = net.n_real + k
    vi = np.arange(net.n_real, n)
    u, v = att.u.to_numpy(), att.v.to_numpy()
    wu = (att.off + att.t).to_numpy(float)
    wv = (att.off + (att.L - att.t)).to_numpy(float)
    loop = u == v  # a loop has one end node: one link, by the shorter way round
    wu = np.where(loop, np.minimum(wu, wv), wu)
    rows = np.concatenate([vi, vi[~loop]])
    cols = np.concatenate([u, v[~loop]])
    w = np.maximum(np.concatenate([wu, wv[~loop]]), 1e-3)  # zero weights would read as "no edge"
    extra = sp.coo_matrix((w, (rows, cols)), shape=(n, n))
    base = net.graph.tocoo()
    base = sp.coo_matrix((base.data, (base.row, base.col)), shape=(n, n))
    return (base + extra + extra.T).tocsr()


def point_distance(att: gpd.GeoDataFrame, D: np.ndarray) -> np.ndarray:
    """Network distance from each attached point to whatever D measures to."""
    du = att.t.to_numpy() + D[att.u.to_numpy()]
    dv = (att.L - att.t).to_numpy() + D[att.v.to_numpy()]
    return att.off.to_numpy() + np.minimum(du, dv)
