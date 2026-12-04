# Can they walk to it?

**Can Auckland children walk, safely, to the school they are guaranteed a place at?**

A home zone gives every child who lives inside it the right to enrol at that school.
This project asks what that right means on foot: how far the walk really is along
streets and paths, whether the guaranteed school is the nearest one, and where the
route to it is hard to walk.

Status: preliminary results (December 2026). Scope: Auckland state primary schools with a
home zone, walking only. An interactive map of the results is in `web/` (see Reproduce).

## Questions

1. **Distance to the guaranteed school.** For every address in a home zone, the walking
   network distance to the zoned school, in four bands grounded in New Zealand evidence:
   - up to 1.3 km: walking or cycling to school is most likely;
   - 1.3 to 2.3 km: the odds fall by about a third;
   - 2.3 to 3.2 km: active travel is close to zero, but the home is under the 3.2 km
     threshold for Ministry of Education school transport assistance (Years 1-8);
   - over 3.2 km.
2. **Guaranteed school vs nearest school.** Where is the nearest school by walking
   distance a different school, which a child could only enter by ballot?
3. **The route**: busy-road crossings without a mapped crossing, speed limits and
   pedestrian and cyclist crashes on the walk to the guaranteed school, and which
   street segments the most children would walk along.

## Preliminary results (4 December 2026)

286 home zones, about 700,000 current addresses and an estimated 168,000 children aged
5-12. Zones overlap: 13% of addresses lie in two or more, and there a family's nearest
guaranteed school counts. One of the 286, Te Pae School, opens on 1 January 2027.

| Walk to the guaranteed school | Share of children | Children (est.) |
|---|---|---|
| up to 1.3 km | 72% | 121,000 |
| 1.3 to 2.3 km | 21% | 36,000 |
| 2.3 to 3.2 km: too far to walk, too close for school transport | 3% | 5,100 |
| over 3.2 km | 4% | 6,200 |

- For 13% of children the nearest school by walking is a school whose zone does not
  cover their home, reachable only by out-of-zone ballot; for those addresses the
  guaranteed school is a median 275 m further. A further 3% live nearest to a school with
  no zone; 11 of those 27 schools teach in te reo Māori and have their own entry criteria.
- The "squeeze band" (2.3-3.2 km) concentrates in a few zones, e.g. Henderson Valley
  (57% of children), Alfriston (45%), Albany and Botany Downs (about 30% each).
- Within the main urban area, more deprived zones have **more** children within 1.3 km
  (median 89% in zones averaging NZDep 9-10 vs 64% in NZDep 1-3): denser housing and
  smaller zones. Distance alone does not explain lower walking rates in deprived areas;
  the route (traffic, crossings, footpaths) is the next thing to test.
- Walking routes are a median 1.48 times the straight-line distance.

Caveats: children are spread evenly over each SA1's current addresses, residential or
not; ages 11-12 are counted in every zone, though a contributing school stops at Year 6;
SA1s whose counts Stats NZ withholds (about 2%) count as zero; 6% of children live within
30 m of a zone boundary, where zone membership is uncertain; 7,000 address rows more than
150 m from a mapped walkable street are left out; distances run to the school's point in
the Schools Directory, not to a gate. Outputs: `outputs/`. In `zone_summary.csv` each
zone counts every child living in it, so children in overlapping zones appear in both.

## Route safety (preliminary, 4 December 2026)

Each child's shortest walk to the guaranteed school, traced street by street. A **busy
road** is an arterial (OSM trunk to tertiary) with a school-time speed limit of 50 km/h or
more, or any other public road at 70 km/h or more (speeds: NZTA National Speed Limit
Register, lowest current value, so variable school-zone limits count at their low
setting; OSM elsewhere). A walk **crosses** a busy road where it passes through a
junction on quiet streets or paths with the busy road running through between them.
Passing the end of a busy road, or joining a road where its limit changes, is not a
crossing. The crossing is **unprotected** unless one of these is mapped close by: a
marked crossing or traffic signals on a busy road in OpenStreetMap (as a node or a
crossing way, within 20 m), or, from Auckland Transport's road asset register, a school
patrol or kea crossing sign or a signal-controlled intersection or crossing (within
30 m). A crossing mapped with no type, or as unmarked, is not protection.

- About **6.5% of children** (roughly 10,900) cross at least one busy road without such a
  crossing on the shortest walk to their guaranteed school. 58% walk along or across a
  busy road at some point.
- The share **falls** with deprivation: 8% in NZDep 1-4 areas, 4.5% in NZDep 9-10.
  Like distance, the mapped route does not explain lower walking in deprived areas.
- By zone the share is highest at Target Road and Clayton Park (about half of the
  children), then Tāmaki, Marina View and Huapai District (about 45%).
- 154 unprotected crossing points lie on the shortest walk of 20 or more children
  (`outputs/route_overview.json`); the 200 busiest are in
  `outputs/route_unprotected_crossings.csv` (e.g. Dairy Flat Highway at Albany School,
  Sunnyside Road at Sunnyvale School, Captain Springs Road at Te Papapa School). At 158
  of the 200, OpenStreetMap mappers recorded an **unmarked** crossing (column
  `osm_evidence`), at 25 a crossing of no stated type, and at 17 nothing. 52 had a
  pedestrian or cyclist crash within 30 m since 2016 (Brighton Road at Parnell School: 6).

The 6.5% is a count under one set of rules, not a measurement. It leaves out crossings
the street-centreline network cannot see (a child who walks along a busy road and has
to change sides, roundabouts, the mouth of a busy road that ends) and crossings of roads
whose footpaths are mapped separately, which the OSMnx walking network omits. An earlier
version of the rule, which counted any junction touching a busy road, gave 9.1%; most of
the difference was places where no busy road is crossed.

**Desk check from the air (top 40 hotspots).** Each of the 40 busiest crossing points was
checked on Auckland Council's 2024-25 urban aerial imagery (about 7 cm), within the same
30 m radius (`outputs/route_hotspot_aerial_check.csv`):

| What the imagery shows | Points | Children (est.) |
|---|---|---|
| No crossing provision on the busy road | 25 | 3,300 |
| A pedestrian refuge or splitter island only | 11 | 1,600 |
| A raised table without zebra stripes | 2 | 160 |
| A zebra crossing | 1 | 150 |
| Cannot tell (possible signals) | 1 | 100 |

One of the 40 (Tripoli Road, Tāmaki School) has a zebra about 25 m from the point that
the map data did not credit, and two have a raised table, one of them beside a school and
possibly a kea crossing. At three more a zebra or signals lies 33-47 m away, outside the
radius: on the ground some children may walk the extra distance to use it, which the
shortest-walk model does not assume. A refuge lets a child cross one direction of traffic
at a time but gives no priority over cars, so it is not counted as protection. This is a
check from above, not a site visit: signals are hard to see in aerial images, and
anything built since the imagery was flown is missed.

Caveats: a crossing missing from both OpenStreetMap and Auckland Transport's register may
still exist on the street, and pedestrian refuges are not counted as protection, so each
hotspot needs a site check. Children are assumed to take the shortest walk, and a
mid-block crossing that is not on the mapped path network is not seen. Speed limits come
from the register for 74% of street segments.

Outputs: `route_by_zone.csv`, `route_overview.json`, `route_unprotected_crossings.csv`,
`route_by_nzdep.json`, `route_flows_urban.png`. An interactive map of the zone results and
crossing hotspots is in `web/` (zone-level data and crossing points only). In
`route_by_zone.csv` and on the map's crossing layer, a child in overlapping zones counts
only in the zone of the nearer school.

## What this is not

Not a school-choice or house-hunting tool. It carries no school ratings, equity index
or house prices. Zone polygons are an approximation of each school's published zone
description: always confirm with the school.

## Data

See [docs/data_sources.md](docs/data_sources.md). No raw data is committed; the fetch
scripts rebuild it from public services that need no API key. Two sources must be
downloaded by hand (see below).

## Reproduce

```bash
uv sync
uv run python -m schoolwalk.fetch schools
# put Enrolmentschememaster.zip and NZDep2023_SA1.xlsx in data/raw/manual/
uv run python -m schoolwalk.zones
uv run python -m schoolwalk.fetch addresses
uv run python -m schoolwalk.fetch census
uv run python -m schoolwalk.fetch osm
uv run python -m schoolwalk.distances
uv run python -m schoolwalk.summary
uv run python -m schoolwalk.fetch speed
uv run python -m schoolwalk.fetch crashes
uv run python -m schoolwalk.fetch crossings
uv run python -m schoolwalk.fetch at
uv run python -m schoolwalk.route
uv run python -m schoolwalk.sitecheck 40   # aerial clips of the top hotspots, kept in data/
uv run python -m schoolwalk.webmap   # aggregates only, into web/data/
python3 -m http.server 8767 --bind 127.0.0.1 --directory web   # then open http://127.0.0.1:8767
```

## Related work

- Better Places Lab, *TEAM: Transport Equity and Access Model* (2026): access to the
  nearest school by walking, cycling and public transport; home zones not yet included.
- Yuan & Chuang (2026), *Examining children's active school travel at the neighbourhood
  scale*, Cities & Health: network distance to the nearest school and active travel by SA2.
- Tang (c. 2020), University of Auckland: home zones of three Auckland primary schools
  compared with their 400 m pedestrian sheds.

## Licence

Code: MIT (see `LICENSE`). Results in `outputs/` and `web/data/` combine:

- OpenStreetMap data, © OpenStreetMap contributors, under the
  [ODbL](https://www.openstreetmap.org/copyright): the walking network, crossings and
  everything derived from them (distances, street flows, crossing points);
- data under CC BY 4.0 from the Ministry of Education, Toitū Te Whenua LINZ, Stats NZ,
  NZ Transport Agency Waka Kotahi and Auckland Transport (home zones: CC BY 3.0 NZ);
- NZDep2023, University of Otago, used under its own terms.

See [docs/data_sources.md](docs/data_sources.md) for each source.
