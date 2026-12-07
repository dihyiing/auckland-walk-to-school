"""Busy-road crossings on a toy crossroads.

Node 0 is the centre; arms of 100 m run west (1), east (2), north (3) and south (4).
A quiet street carries on south from 4 to 5. Which arms are busy varies by test. The
school is on the north arm unless stated.
"""

import geopandas as gpd
import numpy as np
import pandas as pd
import scipy.sparse as sp
from shapely.geometry import LineString, Point

from schoolwalk import network, route
from schoolwalk.paths import CRS

ENDS = {1: (-100, 0), 2: (100, 0), 3: (0, 100), 4: (0, -100)}


def crossroads(busy_arms, protected=False, along_busy=False):
    e = gpd.GeoDataFrame(
        {"u": [0] * 4 + [4], "v": [*ENDS, 5], "a": [0] * 4 + [4], "b": [*ENDS, 5]},
        geometry=[LineString([(0, 0), xy]) for xy in ENDS.values()] + [LineString([(0, -100), (0, -200)])], crs=CRS)
    m = sp.coo_matrix((e.geometry.length, (e.u, e.v)), shape=(6, 6))
    net = network.Net(graph=(m + m.T).tocsr(), edges=e.reset_index(names="eid"), n_real=6, all_edges=e,
                      pair_eid={(a, b): i for i, (a, b) in enumerate(zip(e.a, e.b))})
    busy = np.array([v in busy_arms for v in ENDS] + [False])
    prot = np.zeros(6, bool)
    prot[0] = protected
    return net, route.roads(e, busy, prot, along_busy)


def walk(net, R, home, school=(5, 80)):
    sa = network.attach(net, gpd.GeoSeries([Point(school)], crs=CRS))
    sub = pd.DataFrame(network.attach(net, gpd.GeoSeries([Point(home)], crs=CRS)).drop(columns="geometry"))
    sub["w_kids"] = 2.0
    flow, kids = np.zeros(5), np.zeros(6)
    n_cross, busy_m, touched = route.trace(net, R, sa, sub, 1e6, flow, kids)
    return int(n_cross[0]), float(busy_m[0]), kids[0]


def test_walk_straight_over_a_busy_road_is_one_crossing():
    net, R = crossroads({1, 2})
    assert walk(net, R, (5, -80)) == (1, 0.0, 2.0)


def test_protected_crossing_is_recorded_but_not_counted():
    net, R = crossroads({1, 2}, protected=True)
    assert walk(net, R, (5, -80)) == (0, 0.0, 2.0)


def test_walking_along_a_busy_road_is_not_a_crossing():
    net, R = crossroads({1, 2})
    n_cross, busy_m, kids = walk(net, R, (-80, 5))
    assert (n_cross, kids) == (0, 0.0)
    assert np.isclose(busy_m, 0)  # the child's own edge is not a tree edge


def test_end_of_a_busy_road_and_a_change_of_limit_are_not_crossings():
    net, R = crossroads({1})  # the west arm is busy, the east arm of the same road is not
    assert walk(net, R, (5, -80))[0] == 0
    assert walk(net, R, (80, 5))[0] == 0


def test_busy_road_bending_past_on_one_side_is_not_crossed():
    net, R = crossroads({1, 4})  # busy road turns from west to south; child comes from the east
    assert walk(net, R, (80, 5))[0] == 0


def test_school_on_the_busy_road_is_not_a_crossing():
    net, R = crossroads({1, 2})
    assert walk(net, R, (5, -80), school=(80, 5))[0] == 0


def test_crossing_further_along_the_walk_counts_once():
    net, R = crossroads({1, 2})
    assert walk(net, R, (5, -180)) == (1, 0.0, 2.0)  # two blocks south of the busy road


def test_busy_metres_are_those_walked_along_busy_tree_edges():
    net, R = crossroads({3, 4})  # the child's street and the school's are the busy road
    n_cross, busy_m, _ = walk(net, R, (5, -180))
    assert n_cross == 0 and np.isclose(busy_m, 100)


def test_crossing_one_busy_road_while_on_another_counts_only_in_the_variant():
    # Both roads are busy: the child walks north along one and over the other at the centre.
    net, R = crossroads({1, 2, 3, 4})
    assert walk(net, R, (5, -180))[0] == 0
    net, R = crossroads({1, 2, 3, 4}, along_busy=True)
    assert walk(net, R, (5, -180))[0] == 1
    # Turning from one busy road into another crosses neither of them in full...
    assert walk(net, R, (-80, 5))[0] == 0
    # ...and the variant changes nothing where the walk is on quiet streets.
    net, R = crossroads({1, 2}, along_busy=True)
    assert walk(net, R, (5, -80)) == (1, 0.0, 2.0)
    assert walk(net, R, (-80, 5))[0] == 0


def test_changing_sides_along_a_busy_road_is_not_seen():
    """A known limit, stated in docs/method.md: side streets that meet a busy road 50 m
    apart on opposite sides. The child walks along the busy road between them and must
    cross it somewhere, but no crossing is counted, in the published rule or the variant."""
    lines = [(0, 1, [(-100, 0), (0, 0)]), (1, 2, [(0, 0), (50, 0)]), (2, 3, [(50, 0), (150, 0)]),
             (1, 4, [(0, 0), (0, -100)]), (2, 5, [(50, 0), (50, 100)])]
    e = gpd.GeoDataFrame({"u": [x[0] for x in lines], "v": [x[1] for x in lines], "a": [x[0] for x in lines],
                          "b": [x[1] for x in lines]}, geometry=[LineString(x[2]) for x in lines], crs=CRS)
    m = sp.coo_matrix((e.geometry.length, (e.u, e.v)), shape=(6, 6))
    net = network.Net(graph=(m + m.T).tocsr(), edges=e.reset_index(names="eid"), n_real=6, all_edges=e,
                      pair_eid={(a, b): i for i, (a, b) in enumerate(zip(e.a, e.b))})
    busy = np.array([True, True, True, False, False])
    for along in (False, True):
        R = route.roads(e, busy, np.zeros(6, bool), along)
        sa = network.attach(net, gpd.GeoSeries([Point(53, 80)], crs=CRS))
        sub = pd.DataFrame(network.attach(net, gpd.GeoSeries([Point(3, -80)], crs=CRS)).drop(columns="geometry"))
        sub["w_kids"] = 1.0
        n_cross, busy_m, _ = route.trace(net, R, sa, sub, 1e6, np.zeros(5), np.zeros(6))
        assert int(n_cross[0]) == 0 and np.isclose(busy_m[0], 50)
