"""Whole steps on a toy town: distances, the summary figures, and the crossing rules
that the published tables rest on.

The town is one straight street along y = 0, with nodes every 250 m from x = 0 to
x = 1000. School A (zoned) stands at x = 100, school B (zoned) at x = 450 and school C
(no zone) at x = 980, each 10 m off the street. Zone A covers x 0-500 and zone B
x 400-1000, so they overlap between 400 and 500.
"""

import json

import geopandas as gpd
import networkx as nx
import numpy as np
import osmnx as ox
import pandas as pd
import pytest
from shapely.geometry import LineString, Point, box

from schoolwalk import distances, network, route, summary
from schoolwalk.paths import CRS

NODES_X = [0, 250, 500, 750, 1000]
SCHOOLS = {1: ("A", 100, True), 2: ("B", 450, True), 3: ("C", 980, False)}
# address id: (x, y); every address is 20 m off the street
ADDRESSES = {11: (200, 20), 12: (350, 20), 13: (430, 20), 14: (950, 20)}


@pytest.fixture
def town(tmp_path, monkeypatch):
    raw, interim, processed = tmp_path / "raw", tmp_path / "interim", tmp_path / "processed"
    for d in (raw, interim, processed):
        d.mkdir()
    monkeypatch.setattr(distances, "RAW", raw)
    monkeypatch.setattr(distances, "INTERIM", interim)
    monkeypatch.setattr(distances, "PROCESSED", processed)
    monkeypatch.setattr(network, "MIN_COMPONENT_NODES", 2)

    G = nx.MultiDiGraph(crs=CRS)
    for i, x in enumerate(NODES_X):
        G.add_node(i, x=float(x), y=0.0)
    for i in range(len(NODES_X) - 1):
        for u, v in ((i, i + 1), (i + 1, i)):
            g = LineString([(NODES_X[u], 0), (NODES_X[v], 0)])
            G.add_edge(u, v, geometry=g, length=g.length, highway="residential")
    (raw / "osm" / "2026-01-01").mkdir(parents=True)
    ox.save_graphml(G, raw / "osm" / "2026-01-01" / "walk.graphml")

    gpd.GeoDataFrame({"SchoolID": [1, 2], "Org_Name": ["A", "B"], "Org_Type": "Contributing",
                      "flag_written_only": False, "flag_future_zone": False}, geometry=[box(0, -50, 500, 50), box(400, -50, 1000, 50)],
                     crs=CRS).to_file(interim / "zones.gpkg")
    gpd.GeoDataFrame(
        {"School_Id": list(SCHOOLS), "Org_Name": [n for n, _, _ in SCHOOLS.values()],
         "zoned": [z for _, _, z in SCHOOLS.values()],
         "in_mvp": [z for _, _, z in SCHOOLS.values()]},
        geometry=[Point(x, 10) for _, x, _ in SCHOOLS.values()], crs=CRS).to_file(interim / "schools.gpkg")
    a = gpd.GeoDataFrame(
        {"address_id": [*ADDRESSES, 99], "address_lifecycle": ["Current"] * len(ADDRESSES) + ["Retired"]},
        geometry=[Point(xy) for xy in ADDRESSES.values()] + [Point(200, 20)], crs=CRS)
    (raw / "linz_addresses" / "2026-01-01").mkdir(parents=True)
    a.to_parquet(raw / "linz_addresses" / "2026-01-01" / "addresses_aoi.parquet")
    return tmp_path


def test_distances_on_a_toy_town(town):
    distances.run()
    d = gpd.read_parquet(town / "processed" / "address_distances.parquet")
    got = {(r.address_id, r.SchoolID): (round(r.d_zoned), r.nearest_kind) for r in d.itertuples()}
    assert got == {
        (11, 1): (130, "zoned school"),      # along its own edge to A: 20 + 100 + 10
        (12, 1): (280, "other zone"),        # A is 280 m away, B only 130 m: B's zone does not cover it
        (13, 1): (360, "overlapping zone"),  # in both zones; B is nearer and also guaranteed
        (13, 2): (50, "zoned school"),
        (14, 2): (530, "open"),              # C, with no zone, is 60 m away
    }
    assert 99 not in set(d.address_id)        # retired addresses are left out
    assert d.loc[d.address_id == 14, "d_nearest"].round().tolist() == [60]


def test_summary_counts_each_address_once_at_its_nearest_guaranteed_school(town, tmp_path, monkeypatch):
    distances.run()
    out = tmp_path / "outputs"
    monkeypatch.setattr(summary, "PROCESSED", town / "processed")
    monkeypatch.setattr(summary, "INTERIM", town / "interim")
    monkeypatch.setattr(summary, "OUTPUTS", out)
    monkeypatch.setattr(summary, "figures", lambda *args: None)
    # One SA1 with 4 children and the four addresses: one child each.
    monkeypatch.setattr(summary, "children_per_address", lambda: pd.DataFrame(
        {"address_id": list(ADDRESSES), "sa1": "7000001", "w_kids": 1.0}))
    monkeypatch.setattr(summary, "nzdep", lambda: pd.Series({"7000001": 3}))
    pd.DataFrame({"School_Id": [1, 2], "Urban_Rural_Indicator": "Major urban area"}).to_csv(
        town / "raw" / "directory.csv", index=False)
    monkeypatch.setattr(summary, "latest", lambda pattern: town / "raw" / "directory.csv")
    summary.run()

    over = json.loads((out / "overview.json").read_text())
    assert over["addresses"] == 4 and over["children_est"] == 4
    assert over["addresses_in_two_or_more_zones"] == 1
    assert sum(over["children_share_by_band"].values()) == pytest.approx(1)
    # address 13 counts once, at B (50 m), where B is its own zoned school
    assert over["children_share_nearest"] == {"zoned school": 0.5, "open": 0.25, "other zone": 0.25}
    zs = pd.read_csv(out / "zone_summary.csv", index_col=0)
    assert zs.children_est.tolist() == [3.0, 2.0]   # zone tables count address 13 in both zones
    assert zs.nzdep_mean.tolist() == [3.0, 3.0]


def test_nzdep_codes_join_the_census_codes(tmp_path, monkeypatch):
    """The NZDep file stores SA1 codes as numbers; the census join uses text."""
    pd.DataFrame({"SA12023_code": [7000001, 7000002], "NZDep2023": [2, 9]}).to_excel(
        tmp_path / "NZDep2023_SA1.xlsx", sheet_name="NZDep2023_SA1", index=False)
    monkeypatch.setattr(summary, "MANUAL", tmp_path)
    census = gpd.GeoDataFrame({"sa1": [7000001], "pop_2023": [10], "age_5_9": [5], "age_10_14": [0]},
                              geometry=[box(0, 0, 10, 10)], crs=CRS)
    w = summary.spread(census, gpd.GeoDataFrame({"address_id": [1]}, geometry=[Point(5, 5)], crs=CRS))
    assert w.sa1.map(summary.nzdep()).tolist() == [2]


def test_crossing_tags_say_what_is_marked():
    lay = pd.DataFrame({
        "crossing": ["zebra", "uncontrolled", "", "", "", "island", "unmarked", "", None],
        "crossing_ref": ["", "", "zebra", "", "", "", "zebra", "", None],
        "crossing:markings": ["", "", "", "zebra", "no", "", "", "", None],
    })
    assert route.osm_crossing_class(lay).tolist() == [
        "marked", "marked",
        "marked",     # no type, but crossing_ref=zebra
        "marked",     # no type, but crossing:markings says it is painted
        "unmarked",   # crossing:markings=no
        "unknown",    # a refuge island only: not a marked crossing
        "unmarked",   # an explicit unmarked type wins over crossing_ref
        "unknown", "unknown",
    ]
    # older files have only the crossing column
    assert route.osm_crossing_class(pd.DataFrame({"crossing": ["marked", ""]})).tolist() == ["marked", "unknown"]


def test_children_are_carried_along_the_walk():
    """On the crossroads of test_route: two children from two blocks south cross the busy
    east-west road at the centre; one child already on the busy road does not."""
    from test_route import crossroads

    net, R = crossroads({1, 2})
    sa = network.attach(net, gpd.GeoSeries([Point(5, 80)], crs=CRS))
    sub = pd.DataFrame(network.attach(net, gpd.GeoSeries(
        [Point(5, -180), Point(5, -150), Point(80, 5)], crs=CRS)).drop(columns="geometry"))
    sub["w_kids"] = [1.0, 1.0, 1.0]
    flow, kids = np.zeros(5), np.zeros(6)
    n_cross, _, touched = route.trace(net, R, sa, sub, 1e6, flow, kids)
    assert n_cross.tolist() == [1, 1, 0]
    assert flow.tolist() == [0, 0, 0, 2, 0]   # only whole edges carry flow: the south arm, 0-4
    assert kids[0] == 2 and touched == {0}


def test_hotspot_evidence_and_crashes():
    points = gpd.GeoSeries([Point(0, 0), Point(100, 0), Point(200, 0)], crs=CRS)
    mapped = [gpd.GeoDataFrame({"crossing": ["", "unmarked", ""]},
                               geometry=[Point(5, 0), Point(10, 0), Point(105, 0)], crs=CRS)]
    assert route.osm_evidence(points, mapped).tolist() == [
        "unmarked crossing mapped",          # both kinds within 20 m: unmarked wins
        "crossing of unknown type mapped",
        "nothing mapped",
    ]
    areas = gpd.GeoSeries([Point(0, 0), Point(100, 0).buffer(1)], crs=CRS)
    crashes = gpd.GeoDataFrame(geometry=[Point(25, 0), Point(40, 0), Point(130, 0)], crs=CRS)
    assert route.crashes_within(areas, crashes, 30).tolist() == [1, 1]


def test_hotspot_evidence_looks_only_at_the_busy_road():
    """A kerb ramp mapped over the side street is not evidence about the busy road."""
    busy = gpd.GeoSeries([LineString([(0, 0), (300, 0)])], crs=CRS)
    nodes = gpd.GeoDataFrame({"crossing": ["unmarked", "unmarked"]}, geometry=[Point(0, 12), Point(200, 2)], crs=CRS)
    ways = gpd.GeoDataFrame({"crossing": ["unmarked", "unmarked"]}, crs=CRS, geometry=[
        LineString([(95, 8), (105, 8)]),      # along the footpath, beside the road
        LineString([(250, -8), (250, 8)])])   # over the road
    mapped = [route.on_busy_road(nodes, busy, route.NODE_ON_ROAD_M), route.on_busy_road(ways, busy, route.WAY_ON_ROAD_M)]
    points = gpd.GeoSeries([Point(0, 0), Point(100, 0), Point(200, 0), Point(250, 0)], crs=CRS)
    assert route.osm_evidence(points, mapped).tolist() == [
        "nothing mapped", "nothing mapped", "unmarked crossing mapped", "unmarked crossing mapped"]
