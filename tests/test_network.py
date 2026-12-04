"""Distances along a toy street: a straight 300 m line of three 100 m edges."""

import geopandas as gpd
import numpy as np
import scipy.sparse as sp
from scipy.sparse.csgraph import dijkstra
from shapely.geometry import LineString, Point

from schoolwalk import network
from schoolwalk.distances import band
from schoolwalk.paths import CRS


def toy() -> network.Net:
    xs = [0, 100, 200, 300]
    edges = gpd.GeoDataFrame(
        {"u": [0, 1, 2], "v": [1, 2, 3], "length": [100.0, 100.0, 100.0]},
        geometry=[LineString([(xs[i], 0), (xs[i + 1], 0)]) for i in range(3)], crs=CRS)
    m = sp.coo_matrix((edges.length, (edges.u, edges.v)), shape=(4, 4))
    return network.Net(graph=(m + m.T).tocsr(), edges=edges, n_real=4)


def test_attach_finds_offset_and_position():
    net = toy()
    att = network.attach(net, gpd.GeoSeries([Point(150, 20)], crs=CRS))
    assert att.edge.iloc[0] == 1
    assert np.isclose(att.off.iloc[0], 20)
    assert np.isclose(att.t.iloc[0], 50)


def test_point_to_point_distance_via_virtual_source():
    net = toy()
    school = network.attach(net, gpd.GeoSeries([Point(10, 5)], crs=CRS))
    home = network.attach(net, gpd.GeoSeries([Point(290, 10)], crs=CRS))
    g = network.with_sources(net, school)
    D = dijkstra(g, directed=False, indices=net.n_real)
    d = network.point_distance(home, D)[0]
    assert np.isclose(d, 5 + 280 + 10)  # off the street, along it, off again


def test_bands_follow_nz_thresholds():
    got = band(np.array([1300, 1301, 2300, 3200, 3201])).astype(str).tolist()
    assert got == ["<=1.3 km", "1.3-2.3 km", "1.3-2.3 km", "2.3-3.2 km", ">3.2 km"]


def test_school_on_a_loop_gets_one_link_by_the_shorter_way():
    net = toy()
    att = gpd.GeoDataFrame({"u": [1], "v": [1], "off": [5.0], "t": [30.0], "L": [200.0]},
                           geometry=[Point(100, 30)], crs=CRS)
    g = network.with_sources(net, att)
    assert np.isclose(g[net.n_real, 1], 35)


def test_same_edge_fix_walks_straight_along_the_edge():
    from schoolwalk.distances import same_edge_fix
    a = gpd.GeoDataFrame({"edge": [1, 2], "off": [10.0, 10.0], "t": [20.0, 20.0]}, geometry=[Point(0, 0)] * 2, crs=CRS)
    got = same_edge_fix(np.array([500.0, 500.0]), a, s_edge=1, s_off=5.0, s_t=80.0)
    assert got.tolist() == [75.0, 500.0]


def test_zone_with_stray_lines_keeps_a_boundary():
    from shapely.geometry import GeometryCollection, Polygon
    from schoolwalk.zones import polygonal
    sq = Polygon([(0, 0), (10, 0), (10, 10), (0, 10)])
    g = polygonal(GeometryCollection([sq, LineString([(0, 0), (20, 20)])]))
    assert g.geom_type == "Polygon" and np.isclose(Point(5, 12).distance(g.boundary), 2)


def test_arcgis_paging_stops_on_a_short_count(monkeypatch):
    import pytest
    from schoolwalk import fetch

    class Reply:
        def __init__(self, js): self.js = js
        def raise_for_status(self): pass
        def json(self): return self.js

    def get(url, params, timeout):
        if "returnCountOnly" in params:
            return Reply({"count": 3})
        feats = [{"type": "Feature", "properties": {"n": i}, "geometry": {"type": "Point", "coordinates": [i, i]}}
                 for i in range(2)]
        return Reply({"features": feats if params["resultOffset"] == 0 else []})

    monkeypatch.setattr(fetch.session, "get", get)
    with pytest.raises(RuntimeError, match="got 2 features"):
        fetch.arcgis_paged("https://example.invalid/FeatureServer/0", "1=1", "n")
