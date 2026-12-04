# Data sources

Checked 3 December 2026. Every scripted fetch is logged with URL, date and the SHA-256 of the saved file in
`data/raw/manifest.csv`; the two manual downloads and the aerial clips are not.

| Data | Publisher | Access | Licence | Notes |
|---|---|---|---|---|
| Enrolment scheme home zones (`Enrolmentschememaster.zip`) | Ministry of Education | [Education Counts](https://www.educationcounts.govt.nz/data-services/school-enrolment-zones), listed on [data.govt.nz](https://catalogue.data.govt.nz/dataset/school-enrolment-zones). **Manual download**: the site blocks scripts with a browser check. | CC BY 3.0 NZ (data.govt.nz record) | MapInfo. The Ministry warns the polygons have limited spatial resolution and should not be used for spatial queries against cadastral data; we treat addresses near a zone boundary as uncertain. |
| Schools Directory | Ministry of Education | data.govt.nz datastore, resource `4b292323-9fcc-41f8-814b-3c7b19cf14b3` | CC BY 4.0 | Updated nightly; has school type, authority, coordinates and an `Enrolment_Scheme` flag. |
| NZ Addresses | Toitū Te Whenua LINZ | LINZ's public ArcGIS service `LINZ_NZ_Addresses` (no key) | CC BY 4.0 | Weekly. Includes non-residential addresses. |
| 2023 Census totals by topic for individuals by SA1, part 1 (clipped) | Stats NZ | Stats NZ's public ArcGIS service (no key) | CC BY 4.0 | Ages 5-9 and 10-14 weight addresses by children. |
| NZDep2023 by SA1 | University of Otago | [NZDep page](https://www.otago.ac.nz/wellington/research/groups/research-groups-in-the-department-of-public-health/hirp/socioeconomic-deprivation-indexes-nzdep-and-nzidep-department-of-public-health). **Manual download**: the site blocks scripts. | See the NZDep2023 user's manual | Area-level index, not for individuals. |
| Walking network | OpenStreetMap contributors | Overpass API via OSMnx | ODbL | Footpath tagging in Auckland is incomplete; walkable roads are assumed walkable. Fetched with OSMnx's walk filter minus its `sidewalk=separate` exclusions, so that roads whose footpaths are mapped separately stay in the network and crossings of them can be seen. |
| National Speed Limit Register | NZ Transport Agency | NZTA's public ArcGIS service `SpeedLimitZoneFull__View` (no key) | CC BY 4.0 ([ArcGIS item](https://www.arcgis.com/home/item.html?id=aa376f1f2f3643bdac4d18855229239c), checked 4 Dec 2026) | Current limits only; a variable school-zone limit counts at its lowest value. Covers 74% of walk-network segments; OSM `maxspeed` elsewhere. |
| Crash Analysis System | NZ Transport Agency | NZTA's public ArcGIS service `CAS_Data_Public` (no key) | CC BY 4.0 ([ArcGIS item](https://www.arcgis.com/home/item.html?id=8d684f1841fa4dbea6afaefc8a1ba0fc), checked 4 Dec 2026) | Crashes involving a pedestrian or cyclist, 2016 on. Confidentialised; about one month behind. |
| Crossings and traffic signals | OpenStreetMap contributors | Overpass API, nodes tagged `highway=crossing`, `highway=traffic_signals` or `crossing=*` | ODbL | Includes crossing ways (`footway=crossing`). `crossing=unmarked`, `informal`, `no` and crossings with no type do not count as protection, nor does a crossing that is not on a busy road. Mapping is incomplete. |
| Road assets: signs and controlled intersections | Auckland Transport | AT's public ArcGIS service `RoadingService` (no key), layers Signs (school patrol and kea crossing signs only) and Controlled Intersections (`controlled = 'Yes'`) | CC BY 4.0 ([ArcGIS item](https://www.arcgis.com/home/item.html?id=d43c489e7027489b88bcdedffc3be6c6), checked 4 Dec 2026) | From AT's RAMM asset database. Used only to mark busy-road crossings as protected. |
| Aerial imagery 2024-25 (urban, about 7 cm) | Auckland Council | Auckland Council's public map service `Basemap/AerialBasemap` (no key) | CC BY 4.0: the same imagery is published by LINZ as [Auckland 0.075m Urban Aerial Photos (2024-2025)](https://data.linz.govt.nz/layer/121752), captured for Auckland Council (checked 4 Dec 2026) | Used only for the desk check of the top hotspots; the clips stay in `data/` and are not published. |

Not used: the EagleGIS "NZ School Enrolment Zones" layer is generalised for
cartography and under Eagle Technology's own terms of use; at most it serves as a
visual cross-check.
