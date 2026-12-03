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
from scipy.sparse.csgraph import connected_components
from shapely.geometry import LineString

from .paths import CRS

MIN_COMPONENT_NODES = 200


@dataclass
class Net:
    graph: sp.csr_matrix  # symmetric, metres, plus one virtual node per source point
    edges: gpd.GeoDataFrame  # attachable edges: u, v (matrix indices), length, highway, ..., geometry
    n_real: int  # number of real nodes; virtual nodes follow
    all_edges: gpd.GeoDataFrame | None = None  # every undirected edge, indexed by (a, b) with a < b


def load(graphml) -> tuple[Net, gpd.GeoDataFrame]:
    G = ox.load_graphml(graphml)
    G = ox.project_graph(G, to_crs=CRS)
    nodes, edges = ox.graph_to_gdfs(G, nodes=True, edges=True)
    idx = {n: i for i, n in enumerate(nodes.index)}
    cols = ["u", "v", "length", "highway", "maxspeed", "name", "geometry"]
    e = edges.reset_index().reindex(columns=cols).copy()
    for c in ["highway", "maxspeed", "name"]:  # OSMnx keeps lists where ways were merged
        e[c] = e[c].map(lambda x: x if isinstance(x, str) or x is None else
                        (x[0] if isinstance(x, list) and x else (None if pd.isna(x) else str(x))))
    e["u"] = e.u.map(idx)
    e["v"] = e.v.map(idx)
    # One undirected edge per node pair, keeping the shortest of any parallel edges.
    a, b = np.minimum(e.u, e.v), np.maximum(e.u, e.v)
    e["a"], e["b"] = a, b
    e = e[e.a != e.b].sort_values("length").drop_duplicates(["a", "b"])
    e = gpd.GeoDataFrame(e[cols + ["a", "b"]].reset_index(drop=True), crs=CRS)
    n = len(nodes)
    m = sp.coo_matrix((e.length.to_numpy(), (e.u.to_numpy(), e.v.to_numpy())), shape=(n, n))
    g = (m + m.T).tocsr()
    # Drop small disconnected fragments (paths inside school grounds, private lanes
    # with no mapped link to the street) so that no point is attached to one.
    # Islands such as Waiheke keep their own large component.
    _, comp = connected_components(g, directed=False)
    size = np.bincount(comp)
    all_edges = e.set_index(["a", "b"])
    e = e[size[comp[e.u.to_numpy()]] >= MIN_COMPONENT_NODES].reset_index(drop=True)
    return Net(graph=g, edges=e, n_real=n, all_edges=all_edges), nodes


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
    length = net.edges.length.to_numpy()[ei]
    t = t / np.where(L > 0, L, 1) * length  # rescale to the edge's network length
    return gpd.GeoDataFrame(
        {"edge": ei, "u": net.edges.u.to_numpy()[ei], "v": net.edges.v.to_numpy()[ei],
         "off": off, "t": t, "L": length},
        geometry=pts.to_numpy(), crs=CRS, index=points.index,
    )


def with_sources(net: Net, att: gpd.GeoDataFrame) -> sp.csr_matrix:
    """Graph plus one virtual node per attached source point, joined to both edge ends."""
    k = len(att)
    n = net.n_real + k
    vi = np.arange(net.n_real, n)
    rows = np.concatenate([vi, vi])
    cols = np.concatenate([att.u.to_numpy(), att.v.to_numpy()])
    w = np.concatenate([att.off + att.t, att.off + (att.L - att.t)]).astype(float)
    w = np.maximum(w, 1e-3)  # zero weights would read as "no edge" in a sparse matrix
    extra = sp.coo_matrix((w, (rows, cols)), shape=(n, n))
    base = net.graph.tocoo()
    base = sp.coo_matrix((base.data, (base.row, base.col)), shape=(n, n))
    return (base + extra + extra.T).tocsr()


def point_distance(att: gpd.GeoDataFrame, D: np.ndarray) -> np.ndarray:
    """Network distance from each attached point to whatever D measures to."""
    du = att.t.to_numpy() + D[att.u.to_numpy()]
    dv = (att.L - att.t).to_numpy() + D[att.v.to_numpy()]
    return att.off.to_numpy() + np.minimum(du, dv)
