# Can they walk to it?

**How far Auckland children walk to the school they are guaranteed a place at, and which busy roads lie on the way.**

A home zone gives every child who lives inside it the right to enrol at that school
(Education and Training Act 2020, section 74(1)); a child living outside it gets in only
if offered a place under the school's scheme, usually by ballot, or by direction
(section 74(2)).
This project asks what that right means on foot: how far the walk really is along
streets and paths, whether the guaranteed school is the nearest one, and where the
route to it is hard to walk.

**[Open the interactive map](https://dihyiing.github.io/auckland-walk-to-school/)**

Scope: Auckland state primary schools with a home zone, walking only. Results as of
December 2026. The rules and caveats behind every figure are in
[docs/method.md](docs/method.md); the map's source is in `web/`.

## Questions

1. **Distance to the guaranteed school.** For every address in a home zone, the walking
   network distance to the zoned school, in four bands: up to 1.3 km (walking most
   likely), 1.3 to 2.3 km (much less likely), 2.3 to 3.2 km (rare, yet under the 3.2 km
   distance in the Ministry of Education's school transport rule) and over 3.2 km. The
   first two cut-offs are the distance quartiles of Ikeda et al. (2018,
   [doi:10.1016/j.jth.2018.04.007](https://doi.org/10.1016/j.jth.2018.04.007)).
2. **Guaranteed school vs nearest school.** Where is the nearest state school by walking
   distance a different school, which a child could only enter by ballot?
   (State-integrated and private schools are left out of this comparison.)
3. **The route**: busy-road crossings without a mapped crossing, speed limits and
   pedestrian and cyclist crashes on the walk to the guaranteed school, and which
   street segments the most children would walk along.

## Results

286 home zones, about 700,000 current addresses and an estimated 168,000 children aged
5-12, spread evenly over each SA1's addresses.

| Walk to the guaranteed school | Share of children | Children (est.) |
|---|---|---|
| up to 1.3 km | 73% | 122,000 |
| 1.3 to 2.3 km | 21% | 35,000 |
| 2.3 to 3.2 km: walking rare, under the 3.2 km transport distance | 3% | 4,900 |
| over 3.2 km | 4% | 6,200 |

- For 13% of children the nearest state school by walking is a school whose zone does not
  cover their home, reachable only by out-of-zone ballot; for those addresses the
  guaranteed school is a median 267 m further. A further 3% live nearest to a school with
  no zone; 11 of those 24 schools teach in te reo Māori and have their own entry criteria.
- The "squeeze band" (2.3-3.2 km) concentrates in a few zones, e.g. Henderson Valley
  (57% of children), Alfriston (45%), Albany, Botany Downs and St Thomas (about 30% each).
- Within the main urban area, more deprived zones have **more** children within 1.3 km
  (median 90% in zones whose average NZDep rounds to 9-10 vs 64% where it rounds to 1-3):
  denser housing and smaller zones.
- Walking routes are a median 1.47 times the straight-line distance.

![Share of children by walking distance to the guaranteed school](outputs/bands.png)

## Route safety

Each child's shortest walk to the guaranteed school is traced street by street. A **busy
road** is an arterial (OSM trunk to tertiary) with a school-time speed limit of 50 km/h or
more, or any other public road at 70 km/h or more. Crossing one is **unprotected** unless
a marked crossing or traffic signals (OpenStreetMap, within 20 m) or an Auckland
Transport school patrol sign, kea crossing sign or signal-controlled intersection (within
30 m) is mapped close by.

- About **6.7% of children** (roughly 11,300) cross at least one busy road without such a
  crossing on the shortest walk to their guaranteed school. 63% either do that or walk
  the full length of at least one busy-road segment.
- The share **falls** with deprivation: 8-9% in NZDep 1-4 areas, 4% in NZDep 9-10.
- By zone the share is highest at Vauxhall, Whangaparaoa and Clayton Park (about half
  of the children), then Tāmaki and Huapai District (about 45%).
- 155 unprotected crossing points lie on the shortest walk of 20 or more children, e.g.
  Dairy Flat Highway at Albany School, Sunnyside Road at Sunnyvale School and Captain
  Springs Road at Te Papapa School. Of the 200 busiest, 48 had a pedestrian or cyclist
  crash within 30 m since 2016 (Asquith Avenue at Gladstone School and Hart Road at
  Hauraki School: 5 each).
- **Seen from the air**, 21 of the 40 busiest points have no crossing provision on the
  busy road, 16 a refuge or splitter island only, 2 a raised table without zebra
  stripes and 1 a zebra 27 m away (a mapped crossing protects within 20 m).

The 6.7% is a count under one set of rules, not a measurement. Changing one rule at a
time moves it between 6.1% and 8.3% for every rule except one: if tertiary roads do not
count as arterials, it falls to 2.7%. The headline therefore rests mostly on treating
tertiary roads at 50 km/h or more as busy. These variants change the rules, not what the
street-centreline network can see: a child who walks along a busy road and has to change
sides, or whose home stands on one, is not seen crossing it
([docs/method.md](docs/method.md)), so the count misses some crossings as well as some
protection. "Unprotected" means no marked crossing is
mapped: the aerial check is not a site visit, and each hotspot needs checking on the
ground.

![Children per street segment (segments walked by 20 or more) and the busiest unprotected crossings, main urban area](outputs/route_flows_urban.png)

Tables are in `outputs/`: `zone_summary.csv`, `route_by_zone.csv`,
`route_unprotected_crossings.csv`, `route_hotspot_aerial_check.csv`,
`route_sensitivity.json` and others.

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
scripts download it again from public services that need no API key, and two sources must
be downloaded by hand (see below). Those services serve current data, so a rebuild will
give slightly different numbers. `outputs/inputs.csv` lists what these results were built
from, with fetch dates and SHA-256 checksums.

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

- Better Places Lab, *TEAM: Transport Equity and Access Model* (2026,
  <https://github.com/squirmen/transport-equity-access-model>): access to the nearest
  school by walking, cycling and public transport in twenty New Zealand places, by
  hexagon of about 0.1 km². From version 0.12.0 it can count only the state schools that
  must take a child; a hexagon cut by a zone line takes the zones most of its residents
  live in, and TEAM 0.12.1 (`docs/schools.md`) reports that 11% of Auckland's children
  aged 5-10 live outside the zones their hexagon is counted in. This project places each
  address in its zones directly, for one city and walking only. Three checks here follow
  TEAM's.
- Yuan X & Chuang I-T (2026), "Examining children's active school travel at the
  neighbourhood scale: accessibility and ethno-socioeconomic disparities in Auckland,
  New Zealand", *Cities & Health*
  ([doi:10.1080/23748834.2026.2653354](https://doi.org/10.1080/23748834.2026.2653354)):
  distance to the nearest school and the 2018 Census travel to education of children
  aged 5-14, across 301 SA2s in urban Auckland. Active travel is much more likely within
  1.2 km of the nearest school.
- Tang A (c. 2020), [*The built environment and its impacts on the walkability for
  children within primary school catchment areas: case studies of primary schools in
  Auckland*](https://www.herengaanuku.govt.nz/assets/Publication/Files/The-built-environment-and-its-impacts-on-the-walkability-for-children-within-primary-school-catchment-areas.pdf),
  Bachelor of Urban Planning (Honours) dissertation, University of Auckland; also listed
  as Tang A & Mohammadzadeh M (2021), *Journal of Transport & Health* 22, 101217
  ([doi:10.1016/j.jth.2021.101217](https://doi.org/10.1016/j.jth.2021.101217)). The
  zones of Sylvia Park, Takapuna and Newmarket primary schools (290-360 ha) are six to
  seven times the 50 ha within a 400 m pedestrian shed.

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
