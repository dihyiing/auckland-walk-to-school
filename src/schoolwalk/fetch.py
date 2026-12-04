"""Download open data into data/raw/<source>/<date>/ and record provenance.

Usage:
  uv run python -m schoolwalk.fetch schools     # MoE Schools Directory (data.govt.nz, no key)
  uv run python -m schoolwalk.fetch addresses   # LINZ NZ Addresses in the AOI (LINZ public ArcGIS service, no key)
  uv run python -m schoolwalk.fetch census      # 2023 Census by SA1, ages (Stats NZ public ArcGIS service, no key)
  uv run python -m schoolwalk.fetch speed       # NZTA National Speed Limit Register zones (public, no key)
  uv run python -m schoolwalk.fetch crashes     # NZTA CAS pedestrian and cyclist crashes since 2016 (public)
  uv run python -m schoolwalk.fetch crossings   # OSM crossings and traffic signals (Overpass)
  uv run python -m schoolwalk.fetch at          # Auckland Transport patrol/kea crossing signs, signals
  uv run python -m schoolwalk.fetch osm         # OSM walking network for the AOI (Overpass; islands kept)
  uv run python -m schoolwalk.fetch grounds     # LINZ NZ Facilities school grounds (public, no key)
  uv run python -m schoolwalk.fetch travel      # 2023 Census main means of travel to education by SA2
  uv run python -m schoolwalk.fetch inputs      # no download: write outputs/inputs.csv from the manifest

Two sources sit behind a browser check that scripts cannot pass, and we do not
disguise this script as a browser. Download them by hand into data/raw/manual/:
  - MoE enrolment zones: Enrolmentschememaster.zip from
    https://www.educationcounts.govt.nz/data-services/school-enrolment-zones
  - NZDep2023 by SA1 (NZDep2023_SA1.xlsx) from the University of Otago NZDep page.
"""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
import sys
from pathlib import Path

import geopandas as gpd
import pandas as pd
import requests

from .paths import CRS, INTERIM, RAW, USER_AGENT

TODAY = dt.date.today().isoformat()
MANIFEST = RAW / "manifest.csv"

SCHOOLS_RESOURCE = "4b292323-9fcc-41f8-814b-3c7b19cf14b3"  # (New) Schools Directory, CC BY 4.0
CKAN = "https://catalogue.data.govt.nz/api/3/action/datastore_search"
# Public ArcGIS services run by the data owners themselves: no API key needed.
LINZ_ADDR_FS = ("https://services.arcgis.com/xdsHIIxuCWByZiCB/arcgis/rest/services/"
                "LINZ_NZ_Addresses/FeatureServer/0")  # LINZ, CC BY 4.0
ADDR_FIELDS = "address_id,unit,territorial_authority,is_land,address_lifecycle"
STATS_CENSUS_FS = ("https://services2.arcgis.com/vKb0s8tBIA3bdocZ/arcgis/rest/services/"
                   "2023_Census_totals_by_topic_for_individuals_by_SA1/FeatureServer/0")  # Stats NZ, clipped
NSLR_FS = ("https://services.arcgis.com/CXBb7LAjgIIdcsPt/arcgis/rest/services/"
           "SpeedLimitZoneFull__View/FeatureServer/0")  # NZTA, CC BY 4.0
NSLR_FIELDS = ("speedLimitZoneId,speedLimitZoneValue,speedLimitZoneMinValue,speedLimitZoneMaxValue,"
               "speedCategoryName,speedLimitZoneReasonName,whenEffective,whenIneffective")
CAS_FS = ("https://services.arcgis.com/CXBb7LAjgIIdcsPt/ArcGIS/rest/services/"
          "CAS_Data_Public/FeatureServer/0")  # NZTA Crash Analysis System, public
CAS_FIELDS = ("crashYear,crashSeverity,pedestrian,bicycle,speedLimit,urban,crashLocation1,crashLocation2,"
              "fatalCount,seriousInjuryCount,minorInjuryCount")
# SA1 code; usually resident population 2023; ages 5-9 and 10-14 in 2023.
CENSUS_FIELDS = {"SA12023_V1_00": "sa1", "VAR_1_3": "pop_2023", "VAR_1_50": "age_5_9", "VAR_1_51": "age_10_14"}

session = requests.Session()
session.headers["User-Agent"] = USER_AGENT


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def record(source: str, url: str, path: Path, n: int | None = None) -> None:
    """Append one provenance row: what was fetched, from where, when, and its checksum."""
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    new = not MANIFEST.exists()
    with open(MANIFEST, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["source", "fetched", "url", "path", "rows", "sha256"])
        w.writerow([source, TODAY, url, path.relative_to(RAW), n, sha256(path)])
    print(f"{source}: {path} ({n} rows)")


def out_dir(source: str) -> Path:
    d = RAW / source / TODAY
    d.mkdir(parents=True, exist_ok=True)
    return d


def fetch_schools() -> Path:
    rows, offset = [], 0
    while True:
        r = session.get(CKAN, params={"resource_id": SCHOOLS_RESOURCE, "limit": 1000, "offset": offset}, timeout=60)
        r.raise_for_status()
        recs = r.json()["result"]["records"]
        if not recs:
            break
        rows += recs
        offset += len(recs)
    df = pd.DataFrame(rows).drop(columns=["_id"])
    p = out_dir("moe_schools") / "schools_directory.csv"
    df.to_csv(p, index=False)
    record("moe_schools", f"{CKAN}?resource_id={SCHOOLS_RESOURCE}", p, len(df))
    return p


def aoi() -> gpd.GeoDataFrame:
    p = INTERIM / "aoi.gpkg"
    if not p.exists():
        sys.exit(f"{p} missing: run `uv run python -m schoolwalk.zones` first")
    return gpd.read_file(p)


def arcgis_paged(url: str, where: str, fields: str, bounds=None, page: int = 2000) -> gpd.GeoDataFrame:
    """Query a public ArcGIS FeatureServer layer in pages, returning EPSG:2193."""
    base = {"where": where, "outFields": fields, "outSR": 2193, "f": "geojson",
            "orderByFields": "OBJECTID", "resultRecordCount": page}
    if bounds is not None:
        xmin, ymin, xmax, ymax = bounds
        base |= {"geometry": f"{xmin},{ymin},{xmax},{ymax}", "geometryType": "esriGeometryEnvelope",
                 "inSR": 2193, "spatialRel": "esriSpatialRelIntersects"}
    # Ask for the total first: a page that comes back empty by mistake would otherwise
    # end the loop early and leave a short file that looks complete.
    r = session.get(f"{url}/query", params=base | {"returnCountOnly": "true", "f": "json"}, timeout=300)
    r.raise_for_status()
    expected = r.json().get("count")
    parts, offset = [], 0
    while True:
        r = session.get(f"{url}/query", params=base | {"resultOffset": offset}, timeout=300)
        r.raise_for_status()
        js = r.json()
        if "error" in js:
            raise RuntimeError(f"ArcGIS error from {url}: {js['error']}")
        feats = js.get("features", [])
        if not feats:
            break
        g = gpd.GeoDataFrame.from_features(feats, crs=CRS)
        parts.append(g)
        offset += len(g)
        if offset % 50000 < page:
            print(f"  {offset:,} features")
    if expected is not None and offset != expected:
        raise RuntimeError(f"{url}: got {offset:,} features, the service counts {expected:,}; fetch again")
    if not parts:
        raise RuntimeError(f"{url}: no features match")
    out = pd.concat(parts, ignore_index=True)
    return gpd.GeoDataFrame(out, geometry="geometry", crs=CRS)


def fetch_addresses() -> Path:
    a = aoi()
    g = arcgis_paged(LINZ_ADDR_FS, "1=1", ADDR_FIELDS, a.total_bounds)
    g = g[g.intersects(a.union_all())]
    p = out_dir("linz_addresses") / "addresses_aoi.parquet"
    g.to_parquet(p)
    record("linz_addresses", LINZ_ADDR_FS, p, len(g))
    return p


LINZ_FACILITIES_FS = ("https://services.arcgis.com/xdsHIIxuCWByZiCB/arcgis/rest/services/"
                      "LINZ_NZ_Facilities/FeatureServer/0")


def fetch_grounds() -> Path:
    """School grounds from LINZ NZ Facilities; source_facility_id is the MoE school number."""
    a = aoi()
    g = arcgis_paged(LINZ_FACILITIES_FS, "use_ = 'School'", "source_facility_id,name,use_type,last_modified",
                     a.total_bounds)
    p = out_dir("linz_facilities") / "school_grounds_aoi.parquet"
    g.to_parquet(p)
    record("linz_facilities", LINZ_FACILITIES_FS, p, len(g))
    return p


STATS_SA2_FS = ("https://services2.arcgis.com/vKb0s8tBIA3bdocZ/arcgis/rest/services/"
                "2023_Census_totals_by_topic_for_individuals_by_SA2/FeatureServer/3")  # part 2, not clipped
# Main means of travel to education, by usual residence address, 2023.
TRAVEL_FIELDS = {"SA22023_V1_00": "sa2", "VAR_2_173": "walk_or_jog", "VAR_2_169": "study_at_home",
                 "VAR_2_181": "total_stated"}


def fetch_travel() -> Path:
    a = aoi()
    g = arcgis_paged(STATS_SA2_FS, "1=1", ",".join(TRAVEL_FIELDS), a.total_bounds)
    g = g.rename(columns=TRAVEL_FIELDS)
    p = out_dir("statsnz_census_sa2") / "census2023_sa2_travel_to_education.parquet"
    g.to_parquet(p)
    record("statsnz_census_sa2", STATS_SA2_FS, p, len(g))
    return p


def fetch_census() -> Path:
    a = aoi()
    g = arcgis_paged(STATS_CENSUS_FS, "1=1", ",".join(CENSUS_FIELDS), a.total_bounds)
    g = g.rename(columns=CENSUS_FIELDS)
    p = out_dir("statsnz_census_sa1") / "census2023_sa1_age.parquet"
    g.to_parquet(p)
    record("statsnz_census_sa1", STATS_CENSUS_FS, p, len(g))
    return p


def fetch_speed() -> Path:
    a = aoi()
    g = arcgis_paged(NSLR_FS, "whenIneffective IS NULL OR whenIneffective > CURRENT_TIMESTAMP",
                     NSLR_FIELDS, a.total_bounds)
    p = out_dir("nzta_nslr") / "speed_zones_aoi.parquet"
    g.to_parquet(p)
    record("nzta_nslr", NSLR_FS, p, len(g))
    return p


def fetch_crashes() -> Path:
    a = aoi()
    g = arcgis_paged(CAS_FS, "(pedestrian > 0 OR bicycle > 0) AND crashYear >= 2016", CAS_FIELDS, a.total_bounds)
    p = out_dir("nzta_cas") / "ped_cycle_crashes_aoi.parquet"
    g.to_parquet(p)
    record("nzta_cas", CAS_FS, p, len(g))
    return p


AT_ROADING = "https://services2.arcgis.com/JkPEgZJGxhSjYOo0/arcgis/rest/services/RoadingService/FeatureServer"
AT_PATROL_WHERE = ("sign_class = 'Kea Crossing' OR sign_type = 'PC 4' "
                   "OR UPPER(legend_note) LIKE '%SCHOOL PATROL%'")


def fetch_at() -> Path:
    """Auckland Transport road assets (RAMM): school patrol and kea crossing signs, and
    signal-controlled intersections and mid-block signalised pedestrian crossings."""
    a = aoi()
    signs = arcgis_paged(f"{AT_ROADING}/0", AT_PATROL_WHERE, "OBJECTID,sign_type,sign_class,legend_note,road_name",
                         a.total_bounds)
    signs["kind"] = "school patrol or kea crossing sign"
    ctrl = arcgis_paged(f"{AT_ROADING}/2", "controlled = 'Yes'", "OBJECTID,intersection_type,ped_crossing_flg",
                        a.total_bounds)
    ctrl["kind"] = "signal-controlled intersection or crossing"
    g = gpd.GeoDataFrame(pd.concat([signs, ctrl], ignore_index=True), geometry="geometry", crs=CRS)
    p = out_dir("at_roading") / "at_crossing_assets.parquet"
    g.to_parquet(p)
    record("at_roading", f"{AT_ROADING} (layer 0 where {AT_PATROL_WHERE}; layer 2 controlled = 'Yes')", p, len(g))
    print(g.kind.value_counts().to_string())
    return p


OVERPASS = "https://overpass-api.de/api/interpreter"
# What a crossing is: its type, and the two tags that can say it is marked when the type is missing.
CROSSING_TAGS = ("crossing", "crossing_ref", "crossing:markings")


def overpass(q: str) -> list[dict]:
    """POST one Overpass query, retrying politely if the server is busy."""
    import time

    for attempt in range(5):
        try:
            r = session.post(OVERPASS, data={"data": q}, timeout=400)
            if r.status_code == 200:
                js = r.json()
                if "remark" not in js:  # a timeout or memory error arrives as 200 with a remark
                    return js["elements"]
                print(f"  Overpass gave up ({js['remark'][:80]}); retrying")
            else:
                print(f"  Overpass {r.status_code}; retrying")
        except (requests.ConnectionError, requests.Timeout) as err:
            print(f"  Overpass unreachable ({type(err).__name__}); retrying")
        time.sleep(60 * (attempt + 1))
    sys.exit("Overpass did not answer after 5 tries")


def fetch_crossings() -> Path:
    """Crossings in the AOI's bounding box: crossing and signal nodes, and crossings
    mapped as ways (footway=crossing, cycleway=crossing) with their geometry."""
    from shapely.geometry import LineString

    w, so, e, n = aoi().to_crs(4326).total_bounds
    bb = f"({so},{w},{n},{e})"
    els = overpass(f"[out:json][timeout:300];(node[highway=crossing]{bb};"
                   f"node[highway=traffic_signals]{bb};node[crossing]{bb};);out;")
    df = pd.DataFrame([{"id": x["id"], "lon": x["lon"], "lat": x["lat"],
                        "highway": x.get("tags", {}).get("highway", "")}
                       | {k: x.get("tags", {}).get(k, "") for k in CROSSING_TAGS} for x in els])
    f = gpd.GeoDataFrame(df, geometry=gpd.points_from_xy(df.lon, df.lat), crs=4326).to_crs(CRS)
    p = out_dir("osm") / "crossings.parquet"
    f.drop(columns=["lon", "lat"]).to_parquet(p)
    record("osm_crossings", OVERPASS + " (node highway=crossing|traffic_signals, crossing=*)", p, len(f))

    els = overpass(f"[out:json][timeout:300];(way[footway=crossing]{bb};way[cycleway=crossing]{bb};"
                   f"way[highway=crossing]{bb};);out tags geom;")
    rows = [{"id": x["id"]} | {k: x.get("tags", {}).get(k, "") for k in CROSSING_TAGS}
            | {"geometry": LineString([(g["lon"], g["lat"]) for g in x["geometry"]])}
            for x in els if len(x.get("geometry", [])) >= 2]
    g = gpd.GeoDataFrame(rows, geometry="geometry", crs=4326).to_crs(CRS)
    pw = out_dir("osm") / "crossing_ways.parquet"
    g.to_parquet(pw)
    record("osm_crossing_ways", OVERPASS + " (way footway|cycleway|highway=crossing)", pw, len(g))
    return p


# OSMnx's own "walk" filter (2.2) without its last four clauses, which drop every road
# tagged sidewalk=separate. Those are mostly arterials whose footpaths are mapped as
# their own ways; without the road itself, no walk can be seen to cross it.
WALK_FILTER = ('["highway"]["area"!~"yes"]["access"!~"private"]'
               '["highway"!~"abandoned|bus_guideway|construction|cycleway|motor|no|planned|platform|proposed|'
               'raceway|razed|rest_area|services"]["foot"!~"no"]["service"!~"private"]')


def fetch_osm() -> Path:
    import osmnx as ox

    ox.settings.useragent = USER_AGENT
    ox.settings.cache_folder = str(RAW / "osm" / "overpass_cache")
    a = aoi().to_crs(4326)
    G = ox.graph_from_polygon(a.union_all(), network_type="walk", custom_filter=WALK_FILTER, simplify=True,
                              retain_all=True)
    p = out_dir("osm") / "walk.graphml"
    ox.save_graphml(G, p)
    record("osm", "https://overpass-api.de (OSMnx network_type=walk, roads with sidewalk=separate kept)", p, G.number_of_edges())
    meta = {"fetched": TODAY, "nodes": G.number_of_nodes(), "edges": G.number_of_edges(), "osmnx": ox.__version__}
    (p.parent / "walk_meta.json").write_text(json.dumps(meta, indent=2))
    return p


def inputs_table() -> Path:
    """Publish what the results were built from: the latest fetch of each source and the
    two manual downloads, with dates and checksums. data/ itself is never committed."""
    from .paths import MANUAL, OUTPUTS

    m = pd.read_csv(MANIFEST).drop_duplicates("source", keep="last")
    rows = m[["source", "fetched", "url", "rows", "sha256"]].to_dict("records")
    for f in sorted(MANUAL.iterdir()):
        if f.is_file() and not f.name.startswith("."):
            got = dt.date.fromtimestamp(f.stat().st_mtime).isoformat()
            rows.append({"source": f"manual: {f.name}", "fetched": got, "url": "downloaded by hand, see docs/data_sources.md",
                         "rows": None, "sha256": sha256(f)})
    p = OUTPUTS / "inputs.csv"
    pd.DataFrame(rows).astype({"rows": "Int64"}).to_csv(p, index=False)
    print(f"wrote {p} ({len(rows)} inputs)")
    return p


if __name__ == "__main__":
    jobs = {"schools": fetch_schools, "addresses": fetch_addresses, "census": fetch_census, "osm": fetch_osm, "grounds": fetch_grounds, "travel": fetch_travel,
            "speed": fetch_speed, "crashes": fetch_crashes, "crossings": fetch_crossings, "at": fetch_at, "inputs": inputs_table}
    if len(sys.argv) != 2 or sys.argv[1] not in jobs:
        sys.exit(__doc__)
    jobs[sys.argv[1]]()
