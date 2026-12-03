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
