"""The pieces between the network and the published tables."""

import geopandas as gpd
import networkx as nx
import numpy as np
import osmnx as ox
import pandas as pd
import pytest
from shapely.geometry import LineString, Point, box

from schoolwalk import network, route
from schoolwalk.distances import nearest_kinds, zoned_school_ids
from schoolwalk.paths import CRS
from schoolwalk.summary import spread
from schoolwalk.zones import one_zone_per_school


def test_load_keeps_crescents_and_loops_and_drops_fragments(tmp_path, monkeypatch):
    """Streets 0-1 and 0-4, a crescent that leaves 0 and rejoins at 1, a loop at 1, and
    a two-node fragment 2-3 with no link to the rest."""
    monkeypatch.setattr(network, "MIN_COMPONENT_NODES", 3)
    G = nx.MultiDiGraph(crs="EPSG:2193")
    for i, (x, y) in enumerate([(0, 0), (100, 0), (5000, 5000), (5100, 5000), (0, -100)]):
        G.add_node(i, x=float(x), y=float(y))
    lines = {
        (0, 1): [[(0, 0), (100, 0)], [(0, 0), (50, 80), (100, 0)]],
        (1, 1): [[(100, 0), (150, 50), (150, -50), (100, 0)]],
        (2, 3): [[(5000, 5000), (5100, 5000)]],
        (0, 4): [[(0, 0), (0, -100)]],
    }
    for (u, v), geoms in lines.items():
        for xy in geoms:
            g = LineString(xy)
            G.add_edge(u, v, geometry=g, length=g.length, highway="residential")
            if u != v:
                G.add_edge(v, u, geometry=LineString(xy[::-1]), length=g.length, highway="residential")
    path = tmp_path / "toy.graphml"
    ox.save_graphml(G, path)
    net, nodes = network.load(path)

    assert len(net.all_edges) == 5  # each physical edge once, both directions folded
    # Headings at a junction are read off each line's ends: it must run from u to v.
    E, xy = net.all_edges, nodes.geometry.get_coordinates().to_numpy()
    for u, v, g in zip(E.u, E.v, E.geometry):
        assert np.allclose(g.coords[0], xy[u]) and np.allclose(g.coords[-1], xy[v])
    assert np.isclose(net.graph[0, 1], 100)  # routing takes the straight street
    home = network.attach(net, gpd.GeoSeries([Point(50, 78)], crs=CRS))  # on the crescent
    assert np.isclose(home.L.iloc[0], 2 * np.hypot(50, 80)) and home.off.iloc[0] < 3
    on_loop = network.attach(net, gpd.GeoSeries([Point(151, 0)], crs=CRS))
    assert on_loop.u.iloc[0] == on_loop.v.iloc[0] == 1
    far = network.attach(net, gpd.GeoSeries([Point(5050, 5001)], crs=CRS))
    assert far.off.iloc[0] > 1000  # the fragment is not attachable


def test_nearest_school_in_an_overlapping_zone_is_not_another_zone():
    # Address 1 lies in zones 10 and 20; address 2 only in zone 10. School 30 has no zone.
    kinds = nearest_kinds(address_id=[1, 1, 2, 2, 2][:4], zone_id=[10, 20, 10, 10], nearest_id=[20, 20, 20, 30],
                          zoned_ids={10, 20})
    assert kinds.tolist() == ["overlapping zone", "zoned school", "other zone", "open"]


def test_children_weights_sum_back_to_the_census():
    census = gpd.GeoDataFrame(
        {"sa1": [1, 2, 3], "pop_2023": [100, 100, 100], "age_5_9": [9, 6, -999], "age_10_14": [5, 0, 12]},
        geometry=[box(0, 0, 10, 10), box(10, 0, 20, 10), box(20, 0, 30, 10)], crs=CRS)
    addr = gpd.GeoDataFrame({"address_id": [1, 2, 3, 4, 5]},
                            geometry=[Point(1, 1), Point(2, 2), Point(3, 3), Point(15, 5), Point(99, 99)], crs=CRS)
    w = spread(census, addr).set_index("address_id").w_kids
    assert np.isclose(w[[1, 2, 3]].sum(), 9 + 0.6 * 5) and np.isclose(w[4], 6)
    assert 5 not in w.index  # outside every SA1: no children, not an error
    # a withheld (negative) cell counts as zero, not as minus 999 children
    one = spread(census, gpd.GeoDataFrame({"address_id": [9]}, geometry=[Point(25, 5)], crs=CRS))
    assert np.isclose(one.w_kids.iloc[0], 0.6 * 12)


def hot(rows):
    return gpd.GeoDataFrame(
        [{"node": n, "children_est": k, "busy_road": r, "schools": s, "geometry": Point(xy)} for n, k, r, s, xy in rows],
        crs=CRS)


def test_two_carriageways_of_one_road_make_one_crossing_point():
    c = route.cluster(hot([(1, 40.0, "Great South Road", {7}, (0, 0)),
                           (2, 55.0, "Great South Road", {7, 8}, (0, 20)),
                           (3, 10.0, "Queen Street", {9}, (0, 200))]))
    assert sorted(c.children_est) == [10.0, 55.0]  # the larger count, not 95
    big = c[c.children_est == 55].iloc[0]
    assert (big.nodes, big.top_node, big.schools) == (2, 2, {7, 8})


def test_hotspot_coordinates_keep_five_decimals():
    lat, lon = route.latlon(gpd.GeoSeries([Point(1757000.123, 5920000.456)], crs=CRS))
    for v in (lat.iloc[0], lon.iloc[0]):
        assert v == round(v, 5) and v != round(v, 3)
    table = pd.DataFrame({"children_est": [12.34], "lat": lat, "lon": lon}).round({"children_est": 1})
    assert table.lat.iloc[0] == lat.iloc[0]  # rounding the children must not touch the position


def zone_rows(names):
    return gpd.GeoDataFrame({"SchoolID": [1] * len(names), "PolyName": names, "EffectiveDate": ["2020-01-01"] * len(names)},
                            geometry=[box(i, 0, i + 1, 1) for i in range(len(names))], crs=CRS)


def test_zone_polygons_combine_only_in_the_known_ways():
    assert len(one_zone_per_school(zone_rows(["X Zone B (yrs 7-8)", "X Zone A (yrs 1-6)"]))) == 1
    ext = one_zone_per_school(zone_rows(["X School", "X School (Temp Extension)"]))
    assert np.isclose(ext.geometry.iloc[0].area, 2)
    with pytest.raises(SystemExit):
        one_zone_per_school(zone_rows(["X North", "X South"]))


def test_school_point_offsets():
    from shapely.geometry import Point, box
    from schoolwalk.checks import point_offsets

    pts = gpd.GeoSeries({1: Point(50, 50), 2: Point(130, 50), 3: Point(0, 0)})
    grounds = gpd.GeoSeries({1: box(0, 0, 100, 100), 2: box(0, 0, 100, 100)})
    o = point_offsets(pts, grounds)
    assert (o.outside_m[1], o.depth_m[1]) == (0, 50)      # inside, 50 m from the edge
    assert (o.outside_m[2], o.depth_m[2]) == (30, 0)      # 30 m outside
    assert np.isnan(o.outside_m[3])                       # no grounds on record


def test_zone_mismatch():
    from shapely.geometry import box
    from schoolwalk.checks import zone_mismatch

    ours = gpd.GeoSeries({1: box(0, 0, 10, 10), 2: box(0, 0, 10, 10), 9: box(0, 0, 1, 1)})
    theirs = gpd.GeoSeries({1: box(0, 0, 10, 10), 2: box(5, 0, 15, 10)})
    m = zone_mismatch(ours, theirs)
    assert list(m.index) == [1, 2]                        # a school in one copy only is left out
    assert m[1] == 0 and m[2] == pytest.approx(1 - 50 / 150)


def test_near_share_uses_the_nearest_guaranteed_school():
    from schoolwalk.checks import near_share_by_area

    a = pd.DataFrame({"address_id": [1, 1, 2, 3], "area": ["x", "x", "x", "y"],
                      "w_kids": [2.0, 2.0, 2.0, 1.0], "d_zoned": [2000.0, 900.0, 1500.0, 100.0]})
    s = near_share_by_area(a, 1300)
    assert s.kids["x"] == 4 and s.near_share["x"] == 0.5  # address 1 counts once, at 900 m
    assert s.near_share["y"] == 1


def test_cluster_of_a_single_point():
    h = gpd.GeoDataFrame({"node": [1], "children_est": [5.0], "busy_road": ["A"], "schools": [{"x"}]},
                         geometry=[Point(0, 0)], crs=CRS)
    assert len(route.cluster(h)) == 1


def test_tied_crossing_nodes_report_the_lower_node():
    c = route.cluster(hot([(9, 30.0, "A Road", {1}, (0, 0)), (4, 30.0, "A Road", {1}, (0, 10))]))
    assert c.top_node.tolist() == [4]


def test_a_school_kept_as_a_zone_is_zoned_in_the_nearest_school_comparison():
    # School 3 has a zone in the Ministry's file but no scheme in the directory.
    s = pd.DataFrame({"zoned": [True, False, False], "in_mvp": [True, False, True]}, index=[1, 2, 3])
    ids = zoned_school_ids(s)
    assert ids == {1, 3}
    kinds = nearest_kinds(address_id=[7, 8], zone_id=[1, 1], nearest_id=[3, 2], zoned_ids=ids)
    assert kinds.tolist() == ["other zone", "open"]


def test_published_tables_can_be_read_back():
    """Every row of every published table has the header's number of fields."""
    import csv

    from schoolwalk.paths import OUTPUTS

    for f in sorted(OUTPUTS.glob("*.csv")):
        with open(f, newline="") as fh:
            rows = list(csv.reader(fh))
        assert {len(r) for r in rows} == {len(rows[0])}, f.name
        assert len(pd.read_csv(f)) == len(rows) - 1, f.name
