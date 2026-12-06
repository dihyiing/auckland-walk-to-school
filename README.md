# Can they walk to it?

**How far Auckland children walk to the school they are guaranteed a place at, and which busy roads lie on the way.**

A home zone gives every child who lives inside it the right to enrol at that school
(Education and Training Act 2020, section 74(1)); a child living outside it gets in only
by ballot or direction (section 74(2)).
This project asks what that right means on foot: how far the walk really is along
streets and paths, whether the guaranteed school is the nearest one, and where the
route to it is hard to walk.

**[Open the interactive map](https://dihyiing.github.io/auckland-walk-to-school/)**

Status: preliminary results (December 2026). Scope: Auckland state primary schools with a
home zone, walking only. The map's source is in `web/`.

## Questions

1. **Distance to the guaranteed school.** For every address in a home zone, the walking
   network distance to the zoned school, in four bands. The first two cut-offs are the
   distance quartile boundaries used by Ikeda et al. (2018), "Built environment associates of active school travel in New
   Zealand children and youth", *Journal of Transport & Health* 9, 117-131
   ([doi:10.1016/j.jth.2018.04.007](https://doi.org/10.1016/j.jth.2018.04.007)), which
   pooled five studies of 2,844 children and young people aged 6-19 in four cities
   (they are the study's quartiles, not thresholds it tested); the third is the Ministry of Education's
   [distance rule for school transport assistance](https://www.education.govt.nz/parents-and-caregivers/schools-year-0-13/available-assistance/school-transport-assistance):
   - up to 1.3 km: walking or cycling to school is most likely;
   - 1.3 to 2.3 km: the odds of walking or cycling are about a third of those under
     1.3 km (odds ratio 0.29 in the final model, Ikeda et al. Table 4);
   - 2.3 to 3.2 km: the odds are near zero (0.07 for their 2.3-4.2 km quartile), but the
     home is under the 3.2 km distance in the Ministry's school transport rule (Years 1-8).
     The Ministry measures from the home's roadside gate to the front gate of the closest
     state or state-integrated school the child can enrol at, and also requires that no
     suitable public transport runs; this project measures to the guaranteed school's
     point, so the band shows distance only, not eligibility;
   - over 3.2 km.
2. **Guaranteed school vs nearest school.** Where is the nearest state school by walking
   distance a different school, which a child could only enter by ballot?
   (State-integrated and private schools are left out of this comparison.)
3. **The route**: busy-road crossings without a mapped crossing, speed limits and
   pedestrian and cyclist crashes on the walk to the guaranteed school, and which
   street segments the most children would walk along.

## Preliminary results (4 December 2026)

286 home zones, about 700,000 current addresses and an estimated 168,000 children aged
5-12. Zones overlap: 13% of addresses lie in two or more, and there a family's nearest
guaranteed school counts. Two of the 286 are zones for 2027: Te Pae School opens on
1 January 2027, and Western Heights School's amended zone starts that day (the Ministry's
file holds only the newest version of a zone, so the one in force today is not in it).
One, Nga Iwi School, has a zone in the file (in effect since April 2023) but no enrolment
scheme in the Schools Directory of 3 December 2026; it is kept as a zone. One, Richmond
Road School, is listed in the Ministry's release notes as a zone now given by written
description only, so its polygon may be out of date.

| Walk to the guaranteed school | Share of children | Children (est.) |
|---|---|---|
| up to 1.3 km | 73% | 122,000 |
| 1.3 to 2.3 km | 21% | 35,000 |
| 2.3 to 3.2 km: walking rare, under the 3.2 km transport distance | 3% | 4,900 |
| over 3.2 km | 4% | 6,200 |

- For 13% of children the nearest state school by walking is a school whose zone does not
  cover their home, reachable only by out-of-zone ballot; for those addresses the
  guaranteed school is a median 268 m further. A further 3% live nearest to a school with
  no zone; 11 of those 25 schools teach in te reo Māori and have their own entry criteria.
- The "squeeze band" (2.3-3.2 km) concentrates in a few zones, e.g. Henderson Valley
  (57% of children), Alfriston (45%), Albany, Botany Downs and St Thomas (about 30% each).
- Within the main urban area, more deprived zones have **more** children within 1.3 km
  (median 90% in zones whose average NZDep rounds to 9-10 vs 64% where it rounds to 1-3): denser housing and
  smaller zones.
- Walking routes are a median 1.47 times the straight-line distance.

![Share of children by walking distance to the guaranteed school](outputs/bands.png)

Caveats: children are spread evenly over each SA1's current addresses, residential or
not; ages 11-12 are counted in every zone, though a contributing school stops at Year 6;
SA1s whose counts Stats NZ withholds (about 2%) count as zero; 6% of children live within
30 m of a zone boundary, where zone membership is uncertain; 6,500 address rows more than
150 m from the connected walking network are left out (about 0.8% of children, mostly
rural; about 1,000 of the rows stand by a mapped street that has no mapped link to the
rest and is dropped with other small fragments: 17 zones lose 10-22% of their address rows, probably their farthest homes, so
those zones look nearer than they are; see `addresses_excluded` in `zone_summary.csv`);
four zoned schools whose own zones are not loaded (three in the Waikato Region at the
southern edge, and Southern Cross Campus, a composite school) always count as "another
zone" (under 0.1% of children); one unzoned school, Ararimu School, stands beside a
street fragment the network drops, so its walks start 1 km away and it is never the
nearest; distances run to the school's point in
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
30 m). A crossing mapped as unmarked, with no type, or only as a refuge island is not
protection, unless its `crossing_ref` (e.g. zebra) or `crossing:markings` tag says it is marked.

- About **6.8% of children** (roughly 11,400) cross at least one busy road without such a
  crossing on the shortest walk to their guaranteed school. 64% either do that or walk
  the full length of at least one busy-road segment; the figure leaves out children
  whose only contact with a busy road is a protected crossing or the segment their home
  or school stands on.
- The share **falls** with deprivation: 8-9% in NZDep 1-4 areas, 4% in NZDep 9-10.
- By zone the share is highest at Vauxhall, Whangaparaoa and Clayton Park (about half
  of the children), then Tāmaki and Huapai District (about 45%).
- 159 unprotected crossing points lie on the shortest walk of 20 or more children
  (`outputs/route_overview.json`); the 200 busiest are in
  `outputs/route_unprotected_crossings.csv` (e.g. Dairy Flat Highway at Albany School,
  Sunnyside Road at Sunnyvale School, Captain Springs Road at Te Papapa School). At 141
  of the 200, OpenStreetMap mappers recorded an **unmarked** crossing of the busy road
  (column `osm_evidence`), at 14 a crossing of no stated type, and at 45 nothing on the
  busy road (a crossing mapped over the side street does not count here). 48 had a
  pedestrian or cyclist crash within 30 m since 2016 (Asquith Avenue at Gladstone School
  and Hart Road at Hauraki School: 5 each).

The 6.8% is a count under one set of rules, not a measurement. It leaves out crossings
the street-centreline network cannot see: a child who walks along a busy road and has
to change sides, roundabouts, and the mouth of a busy road that ends. It also leaves
out, by rule, a child who arrives or leaves along one busy road and crosses another at
that junction; counting those gives 8.4% (last row of the table).

Changing one rule at a time (`outputs/route_sensitivity.json`) moves it between 6.1%
and 8.4% for every rule except one: if tertiary roads do not count as arterials, the
share falls to 2.7%. The headline therefore rests mostly on treating tertiary roads at
50 km/h or more as busy. The crossing geometry and the shortest-walk assumption are not
varied.

| Rule changed | Share of children |
|---|---|
| As published | 6.8% |
| An OpenStreetMap crossing protects within 30 m, not 20 m | 6.6% |
| ... within 50 m | 6.1% |
| A crossing mapped with no type counts as protection | 6.2% |
| A marked crossing on any nearby road counts, not only on a busy road | 6.3% |
| Variable school-zone limits count at their permanent value, not the low one | 7.7% |
| An Auckland Transport asset protects within 50 m, not 30 m | 6.5% |
| Tertiary roads are not arterials | 2.7% |
| Any public road at 60 km/h or more is busy, not 70 | 6.7% |
| Crossing one busy road while walking along another also counts | 8.4% |

Lowering the speed for a non-arterial road to count as busy can lower the share: a
street that becomes busy is then walked along rather than crossed.

**Desk check from the air (top 40 hotspots).** Each of the 40 busiest crossing points was
checked on Auckland Council's 2024-25 urban aerial imagery (about 7 cm), within the same
30 m radius (`outputs/route_hotspot_aerial_check.csv`):

| What the imagery shows | Points | Children (est.) |
|---|---|---|
| No crossing provision on the busy road | 25 | 3,400 |
| A pedestrian refuge or splitter island only | 11 | 1,300 |
| A raised table without zebra stripes | 2 | 160 |
| A zebra crossing | 1 | 150 |
| A signalised pedestrian crossing | 1 | 70 |

One of the 40 (Tripoli Road, Tāmaki School) has a zebra inside the radius. OpenStreetMap
has it, as a marked crossing 27 m from where the shortest walk crosses, just beyond the
20 m within which a crossing counts as protecting a point. Two have a raised table, mapped
as unmarked crossings; neither has an Auckland Transport school patrol or kea crossing
sign within 30 m. One (Ellerton Road, Maungawhau School) has a signalised pedestrian
crossing at the edge of the radius (stop line about 24 m away, crossing lines about 30 m), which neither OpenStreetMap nor the Auckland Transport assets
place close enough to count. At two more a zebra or signals lies 40-47 m away, outside the radius: on the ground some children may walk the extra distance to use it, which the
shortest-walk model does not assume. A refuge lets a child cross one direction of traffic
at a time but gives no priority over cars, so it is not counted as protection. This is a
check from above, not a site visit: signals are hard to see in aerial images, and
anything built since the imagery was flown is missed.

Caveats: a crossing missing from both OpenStreetMap and Auckland Transport's register may
still exist on the street, and pedestrian refuges are not counted as protection, so each
hotspot needs a site check. Children are assumed to take the shortest walk, and a
mid-block crossing that is not on the mapped path network is not seen. Speed limits come
from the register for 74% of street segments.

![Children per street segment (segments walked by 20 or more) and the busiest unprotected crossings, main urban area](outputs/route_flows_urban.png)

Outputs: `route_by_zone.csv`, `route_overview.json`, `route_sensitivity.json`,
`route_unprotected_crossings.csv`, `route_by_nzdep.json`, `route_flows_urban.png`. An interactive map of the zone results and
crossing hotspots is in `web/` (zone-level data and crossing points only). In
`route_by_zone.csv` and on the map's crossing layer, a child in overlapping zones counts
only in the zone of the nearer school.

## Checks against other records

Three checks of the inputs and results against records this project does not otherwise
use (`schoolwalk.checks` with `points`, `zones` or `travel`; results in
`outputs/input_checks.json`). The
first two follow checks that TEAM (see Related work) documents for the same Ministry
files; the third follows its comparison of modelled access with Census travel.

- **Where a school is.** Of the 286 schools' points in the Schools Directory, 275 lie
  inside the school's grounds in LINZ NZ Facilities and 6 lie up to 37 m outside; 5
  schools have no grounds on record. TEAM moves a point only when it is more than 100 m
  outside its grounds, so none is moved here. Inside the grounds the point is a median
  17 m from the edge (90th percentile 42 m): a walk measured to it can differ from the
  walk to a gate by about that much.
- **Zone polygons.** Compared school by school with Eagle Technology's separately
  maintained copy of the zones (as 1 − intersection/union), the median difference is
  0.28% and the 90th percentile 0.55%. Five zones differ by more than 1%: Balmoral
  (we keep its Years 1-6 zone, Eagle's copy joins it with the Years 7-8 one), Western
  Heights, Point View and Stonefields (amended or redrawn in the Ministry's October 2026
  release) and Wymondley Road (1.9%). Eagle's layer is under its own terms: it is read,
  compared and discarded, never saved or published.
- **Do people walk more where the model says school is near?** Across 577 SA2s, the
  share of children within 1.3 km of their guaranteed school rises with the share of
  students who walk to their place of study in the 2023 Census (Spearman's rho 0.55).
  Where under half of children are within 1.3 km the median walking share is 6%; where
  90% or more are, 22%. The Census counts students of every age, not only primary
  pupils, so this shows the pattern is plausible; it is not a calibration.

## What this does not do

- **Ballot places and other schools.** Only the guaranteed place is modelled. Places
  offered outside a zone by ballot, state-integrated schools, kura and schools with no
  enrolment scheme (where any child is entitled to enrol, section 33) are not counted
  as a child's school. State schools without a scheme, kura among them, appear in the
  nearest-school comparison; state-integrated and private schools do not.
- **Years 7-8 and secondary.** Primary zones only.
- **The gate.** Walks end at the school's point in the Schools Directory.
- **Hills, footpaths, lighting.** Distance along mapped streets and paths only; a road
  without a mapped footpath is assumed walkable.
- **Where children actually live and how they travel.** Children are spread evenly over
  each SA1's addresses and assumed to take the shortest walk.
- **Site conditions.** Crossings come from maps and one desk check from the air.
- **School choice or house hunting.** No school ratings, equity index or house prices.
  Zone polygons approximate each school's published zone description: always confirm
  with the school.

## Data

See [docs/data_sources.md](docs/data_sources.md). No raw data is committed; the fetch
scripts download it again from public services that need no API key. Those services
serve current data (addresses weekly, the Schools Directory nightly, OpenStreetMap
continuously), so a rebuild will give slightly different numbers. Even from the same
input files the route tables can differ slightly between machines: one rerun moved 9 of
about 11,400 children and one crossing point, with the shares unchanged. The cause was
not traced; walks that tie in length are the likely one. The aerial check
table is made by hand and must be redone if the list of hotspots changes. `outputs/inputs.csv` lists
what these results were built from, with fetch dates and SHA-256 checksums. Two sources must be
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
uv run python -m schoolwalk.route sensitivity   # the headline share under other rules
uv run python -m schoolwalk.fetch grounds && uv run python -m schoolwalk.checks points
uv run python -m schoolwalk.checks zones        # reads Eagle Technology's layer, keeps none of it
uv run python -m schoolwalk.fetch travel && uv run python -m schoolwalk.checks travel
uv run python -m schoolwalk.fetch inputs        # outputs/inputs.csv, from the fetch log
uv run python -m schoolwalk.sitecheck 40   # aerial clips of the top hotspots, kept in data/
uv run python -m schoolwalk.webmap   # aggregates only, into web/data/
python3 -m http.server 8767 --bind 127.0.0.1 --directory web   # then open http://127.0.0.1:8767
```

Tests use toy data only and need none of the downloads: `uv run pytest`.

## Related work

- Better Places Lab, *TEAM: Transport Equity and Access Model* (2026): access to the
  nearest school by walking, cycling and public transport in twenty New Zealand places, by
  hexagon of about 0.1 km². From version 0.12.0 (November 2026) it can count only the
  state schools that must take a child ("In zone"); a hexagon cut by a zone line takes
  the zones most of its residents live in, and TEAM 0.12.1 (13 November 2026,
  `docs/schools.md`) reports that 11% of Auckland's children aged 5-10 live outside the
  zones their hexagon is counted in. This project places each address in its zones
  directly, for one city and walking only, so it skips that step; it has its own
  uncertainty at zone boundaries (see the caveats). As of 0.12.1 TEAM's documented
  limits say it does not cover personal safety on the walk. Three
  checks here follow TEAM's (see Checks against other records).
  <https://github.com/squirmen/transport-equity-access-model>
- Yuan X & Chuang I-T (2026), "Examining children's active school travel at the
  neighbourhood scale: accessibility and ethno-socioeconomic disparities in Auckland,
  New Zealand", *Cities & Health*
  ([doi:10.1080/23748834.2026.2653354](https://doi.org/10.1080/23748834.2026.2653354)):
  distance to the nearest school and children's active travel across Auckland
  neighbourhoods, from the 2018 Census (read from the abstract only).
- Tang A & Mohammadzadeh M (2021), "The built environment and its impacts on the
  walkability for children within primary school catchment areas: case studies of
  primary schools in Auckland, New Zealand", *Journal of Transport & Health* 22, 101217
  ([doi:10.1016/j.jth.2021.101217](https://doi.org/10.1016/j.jth.2021.101217)), from
  Tang's Bachelor of Urban Planning (Honours) dissertation at the University of
  Auckland: the zones of Sylvia Park, Takapuna and Newmarket primary schools set against
  their 400 m pedestrian sheds (not read in full).

## Licence

Code: MIT (see `LICENSE`).

The results combine these sources, each of which must keep its attribution:

- OpenStreetMap data, © OpenStreetMap contributors, under the
  [ODbL 1.0](https://www.openstreetmap.org/copyright): the walking network and crossings;
- data under CC BY 4.0 from the Ministry of Education, Toitū Te Whenua LINZ, Stats NZ,
  NZ Transport Agency Waka Kotahi and Auckland Transport (home zones: CC BY 3.0 NZ);
- NZDep2023 (Atkinson J, Salmond C, Crampton P, Viggers H and Lacey K, 2024,
  `NZDep2023_SA1.xlsx`, University of Otago), CC BY 4.0;
- Auckland Council aerial imagery 2024-25 (published by LINZ, CC BY 4.0): what the
  `aerial_*` columns of `route_hotspot_aerial_check.csv` record was read from it.

Every walking distance, and so every share, band, crossing count and street flow, is
derived from the OpenStreetMap network. The results are therefore licensed as follows:

| Files | Status under the ODbL | Licence |
|---|---|---|
| `outputs/*.csv` except `inputs.csv`, `outputs/*.json`, `web/data/*.geojson` | Derivative Databases | ODbL 1.0 |
| `outputs/*.png` | Produced Works | CC BY 4.0, keeping "© OpenStreetMap contributors" (it is printed on each figure) |
| `outputs/inputs.csv` | not derived from OpenStreetMap | CC BY 4.0 |

The code in this repository is the method by which the Derivative Databases were made
(ODbL section 4.6); the address-level table it builds stays in `data/` and is not published.

See [docs/data_sources.md](docs/data_sources.md) for each source.
