"""The rules behind the route figures, on toy inputs written to a temporary folder:
which edges are busy, what speed an edge gets, what protects a crossing; plus the
distance bands, the same-edge shortcut and what the web export lets out.
"""

import json

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from shapely.geometry import LineString, Point, box

from schoolwalk import distances, route, webmap
from schoolwalk.paths import CRS

DAY_MS = 86_400_000
FETCHED = "2026-06-01"
T0 = int(pd.Timestamp(FETCHED, tz="UTC").timestamp() * 1000)


@pytest.fixture
def raw(tmp_path, monkeypatch):
    """An empty data/raw; route.py reads its inputs from here."""
    monkeypatch.setattr(route, "RAW", tmp_path)
    monkeypatch.setattr(route, "latest", lambda pattern: sorted(tmp_path.glob(pattern))[-1])
    return tmp_path


def put(raw, rel, frame):
    p = raw / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(p)


def test_busy_edges():
    E = pd.DataFrame({"highway": ["primary", "primary", "residential", "residential", "service", "footway", "tertiary"]})
    speed = np.array([50.0, 30.0, 50.0, 70.0, 80.0, 100.0, 60.0])
    assert route.busy_edges(E, speed).tolist() == [
        True,    # arterial at 50
        False,   # arterial slowed to 30 (a school zone)
        False,   # local street at 50
        True,    # any public road at 70
        False,   # service roads never count
        False,   # not a road
        True,    # tertiary counts as arterial
    ]


def test_which_roads_are_arterial_and_how_fast_is_fast_can_be_changed():
    E = pd.DataFrame({"highway": ["tertiary", "secondary", "residential"]})
    speed = np.array([50.0, 50.0, 60.0])
    assert route.busy_edges(E, speed).tolist() == [True, True, False]
    no_tertiary = route.ARTERIAL - {"tertiary", "tertiary_link"}
    assert route.busy_edges(E, speed, arterials=no_tertiary).tolist() == [False, True, False]
    assert route.busy_edges(E, speed, fast_kmh=60).tolist() == [True, True, True]


def speed_zone(geom, value, low=None, start=-10, end=None):
    return {"geometry": geom, "speedLimitZoneValue": value, "speedLimitZoneMinValue": low,
            "whenEffective": T0 + start * DAY_MS, "whenIneffective": None if end is None else T0 + end * DAY_MS}


def test_edge_speeds(raw):
    zones = gpd.GeoDataFrame([
        speed_zone(box(0, -5, 100, 5), 50),                    # edge 0
        speed_zone(box(200, -5, 300, 5), 60, low=30),          # edge 1: variable school zone
        speed_zone(box(400, -5, 500, 5), 80, end=-1),          # edge 2: ended before the fetch
        speed_zone(box(400, -5, 500, 5), 40, start=30),        # edge 2: starts after the fetch
        speed_zone(box(600, -5, 700, 5), 50),                  # edge 3: covers all of it
        speed_zone(box(640, -5, 660, 5), 30),                  # edge 3: overlaps its midpoint only
    ], crs=CRS)
    put(raw, f"nzta_nslr/{FETCHED}/speed_zones_aoi.parquet", zones)
    e = gpd.GeoDataFrame({"maxspeed": [None, None, "70", "20", None]}, crs=CRS, geometry=[
        LineString([(x, 0), (x + 100, 0)]) for x in (0, 200, 400, 600, 800)])

    assert route.edge_speeds(e).tolist() == [
        50,   # the register
        30,   # the school zone's low value
        70,   # no zone in force that day: OpenStreetMap's maxspeed
        50,   # two zones at the midpoint: the one covering more of the edge
        50,   # nothing known: 50
    ]
    assert route.edge_speeds(e, school_time=False)[1] == 60


@pytest.mark.parametrize("order", [[0, 1], [1, 0]])
def test_edge_inside_two_zones_takes_the_lower_limit(raw, order):
    # A school zone drawn over the street's own zone: both cover the whole edge. The lower
    # limit counts, whichever zone the register lists first.
    rows = [speed_zone(box(0, -5, 100, 5), 50), speed_zone(box(-20, -8, 120, 8), 30)]
    put(raw, f"nzta_nslr/{FETCHED}/speed_zones_aoi.parquet", gpd.GeoDataFrame([rows[i] for i in order], crs=CRS))
    e = gpd.GeoDataFrame({"maxspeed": [None]}, crs=CRS, geometry=[LineString([(10, 0), (90, 0)])])
    assert route.edge_speeds(e).tolist() == [30]


def crossing_rows(rows):
    return gpd.GeoDataFrame(rows, columns=["highway", "crossing", "geometry"], crs=CRS)


def test_crossing_protection(raw):
    busy = gpd.GeoSeries([LineString([(0, 0), (1000, 0)])], crs=CRS)   # one busy road along y = 0
    put(raw, f"osm/{FETCHED}/crossings.parquet", crossing_rows([
        ("crossing", "marked", Point(100, 0)),          # a zebra on the busy road
        ("crossing", "unmarked", Point(300, 0)),
        ("crossing", None, Point(500, 0)),              # no type given
        ("traffic_signals", None, Point(700, 0)),
        ("crossing", "marked", Point(900, 40)),         # a zebra on a side street
    ]))
    nodes = gpd.GeoDataFrame(geometry=[Point(x, y) for x, y in [
        (110, 0),    # 0: 10 m from the zebra
        (125, 0),    # 1: 25 m from it
        (300, 0),    # 2: at the unmarked crossing
        (500, 0),    # 3: at the crossing of no type
        (700, 5),    # 4: at the signals
        (900, 30),   # 5: 10 m from the side-street zebra
    ]], crs=CRS)

    assert route.crossing_protection(nodes, busy).tolist() == [True, False, False, False, True, False]
    assert route.crossing_protection(nodes, busy, protect_m=30)[1]
    assert route.crossing_protection(nodes, busy, untyped_counts=True)[3]
    assert route.crossing_protection(nodes, busy, on_busy_only=False)[5]


def test_auckland_transport_assets_protect_within_30_m(raw):
    busy = gpd.GeoSeries([LineString([(0, 0), (1000, 0)])], crs=CRS)
    put(raw, f"osm/{FETCHED}/crossings.parquet", crossing_rows([("crossing", "unmarked", Point(0, 0))]))
    put(raw, f"at_roading/{FETCHED}/at_crossing_assets.parquet",
        gpd.GeoDataFrame(geometry=[Point(500, 12)], crs=CRS))            # a sign on the footpath
    nodes = gpd.GeoDataFrame(geometry=[Point(520, 0), Point(540, 0)], crs=CRS)
    assert route.crossing_protection(nodes, busy).tolist() == [True, False]


def test_bands_close_on_the_right():
    d = np.array([0, 1300, 1300.1, 2300, 2300.1, 3200, 3200.1])
    assert list(distances.band(d)) == ["<=1.3 km", "<=1.3 km", "1.3-2.3 km", "1.3-2.3 km", "2.3-3.2 km",
                                       "2.3-3.2 km", ">3.2 km"]


def test_same_edge_shortcut():
    # Both addresses are 10 m off their edge; the school is 5 m off edge 7, 40 m along it.
    a = pd.DataFrame({"edge": [7, 8], "off": [10.0, 10.0], "t": [100.0, 100.0]})
    d = distances.same_edge_fix(np.array([900.0, 900.0]), a, s_edge=7, s_off=5.0, s_t=40.0)
    assert d.tolist() == [75.0, 900.0]   # 10 + 5 + |100 - 40| along the shared edge; the other is untouched


def test_web_export_lets_out_only_listed_fields(tmp_path, monkeypatch):
    zone = gpd.GeoDataFrame({"SchoolID": [1]}, geometry=[box(1750000, 5910000, 1751000, 5911000)], crs=CRS)
    (tmp_path / "interim").mkdir()
    zone.to_file(tmp_path / "interim" / "zones.gpkg", layer="zones")
    row = {col: 0.5 for col in webmap.ZONE_FIELDS} | {
        "SchoolID": 1, "Org_Name": "Toy School", "Org_Type": "Contributing", "urban_rural": "x",
        "ranked": True, "flag_written_only": False, "addresses": 270, "nzdep_mean": 5.0, "secret": "no"}
    pd.DataFrame([row]).to_csv(tmp_path / "zone_summary.csv", index=False)
    pd.DataFrame([{"SchoolID": 1, "kids_share_unprotected_busy_crossing": 0.1, "median_busy_road_m": 12.0,
                   "addresses_traced": 9}]).to_csv(tmp_path / "route_by_zone.csv", index=False)
    pd.DataFrame([{"children_est": 30.4, "busy_road": "A Road", "schools": "Toy School", "ped_cycle_crashes_30m": 1,
                   "osm_evidence": "nothing", "lat": -36.9, "lon": 174.7, "top_node": 123, "aerial_note": "x"}]
                 ).to_csv(tmp_path / "route_unprotected_crossings.csv", index=False)
    monkeypatch.setattr(webmap, "INTERIM", tmp_path / "interim")
    monkeypatch.setattr(webmap, "OUTPUTS", tmp_path)
    monkeypatch.setattr(webmap, "DATA_OUT", tmp_path)

    webmap.zones()
    webmap.crossings()
    z = json.loads((tmp_path / "zones.geojson").read_text())["features"][0]["properties"]
    c = json.loads((tmp_path / "crossings.geojson").read_text())["features"][0]["properties"]
    assert set(z) == set(webmap.ZONE_FIELDS.values())
    assert set(c) == {"rank", "kids", "road", "schools", "crashes", "evidence", "aerial"}
    assert c["aerial"] is None   # no aerial check table beside it: nothing is said
