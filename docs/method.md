# Method

The rules behind the figures in the [README](../README.md), with their caveats.

## Distance bands

For every address in a home zone, the walking network distance to the zoned school, in
four bands. The first two cut-offs are the distance quartile boundaries used by Ikeda et
al. (2018), "Built environment associates of active school travel in New Zealand children
and youth", *Journal of Transport & Health* 9, 117-131
([doi:10.1016/j.jth.2018.04.007](https://doi.org/10.1016/j.jth.2018.04.007)), which
pooled five studies of 2,844 children and young people aged 6-19 in four cities (they are
the study's quartiles, not thresholds it tested); the third is the Ministry of Education's
[distance rule for school transport assistance](https://www.education.govt.nz/parents-and-caregivers/schools-year-0-13/available-assistance/school-transport-assistance):

- up to 1.3 km: walking or cycling to school is most likely (the study's "active travel"
  also takes in scooters and skateboards);
- 1.3 to 2.3 km: the odds of walking or cycling are about a third of those under 1.3 km
  (odds ratio 0.29 in the final model, Ikeda et al. Table 4);
- 2.3 to 3.2 km: the odds are near zero (0.07 for their 2.3-4.2 km quartile), but the
  home is under the 3.2 km distance in the Ministry's school transport rule (Years 1-8).
  The Ministry measures from the home's roadside gate to the front gate of the closest
  state or state-integrated school the child can enrol at, and also requires that no
  suitable public transport runs; this project measures to the guaranteed school's
  point, so the band shows distance only, not eligibility;
- over 3.2 km.

## Zones and children

Zones overlap: 13% of addresses lie in two or more, and there a family's nearest
guaranteed school counts. Four of the 286 zones need a note:

- Te Pae School opens on 1 January 2027, and Western Heights School's amended zone starts
  that day (the Ministry's file holds only the newest version of a zone, so the one in
  force today is not in it).
- Nga Iwi School has a zone in the file (in effect since April 2023) but no enrolment
  scheme in the Schools Directory of 3 December 2026; it is kept as a zone, and counts as
  a zoned school in the nearest-school comparison too.
- Richmond Road School is listed in the Ministry's release notes as a zone now given by
  written description only, so its polygon may be out of date.

Children are the 2023 Census counts for ages 5-9 plus 0.6 of ages 10-14, by SA1, spread
evenly over each SA1's current addresses. Caveats:

- addresses are counted whether residential or not;
- ages 11-12 are counted in every zone, though a contributing school stops at Year 6;
- SA1s whose counts Stats NZ withholds (about 2%) count as zero;
- 6% of children live within 30 m of a zone boundary, where zone membership is uncertain;
- 6,500 address rows more than 150 m from the connected walking network are left out
  (about 0.8% of children, mostly rural). About 1,000 of the rows stand by a mapped street
  that has no mapped link to the rest and is dropped with other small fragments: 17 zones
  lose 10-22% of their address rows, probably their farthest homes, so those zones look
  nearer than they are (see `addresses_excluded` in `zone_summary.csv`);
- four zoned schools whose own zones are not loaded (three in the Waikato Region at the
  southern edge, and Southern Cross Campus, a composite school) always count as "another
  zone" (under 0.1% of children);
- one unzoned school, Ararimu School, stands beside a street fragment the network drops,
  so its walks start 1 km away and it is never the nearest;
- distances run to the school's point in the Schools Directory, not to a gate.

In `zone_summary.csv` each zone counts every child living in it, so children in
overlapping zones appear in both. In `route_by_zone.csv` and on the map's crossing layer,
a child in overlapping zones counts only in the zone of the nearer school.

## Busy roads and crossings

Each child's shortest walk to the guaranteed school is traced street by street.

A **busy road** is an arterial (OSM trunk to tertiary) with a school-time speed limit of
50 km/h or more, or any other public road at 70 km/h or more. Speeds come from the NZTA
National Speed Limit Register at its lowest current value, so variable school-zone limits
count at their low setting; the register covers 74% of street segments and OSM `maxspeed`
is used elsewhere. Where two zones of the register cover a segment's midpoint, the one
covering more of the segment counts; where they cover it equally (a school zone drawn over
the street's own zone), the lower limit counts.

A walk **crosses** a busy road where it passes through a junction on quiet streets or
paths with the busy road running through between them. Passing the end of a busy road, or
joining a road where its limit changes, is not a crossing.

The crossing is **unprotected** unless one of these is mapped close by:

- a marked crossing or traffic signals on a busy road in OpenStreetMap (as a node or a
  crossing way, within 20 m);
- from Auckland Transport's road asset register, a school patrol or kea crossing sign or
  a signal-controlled intersection or crossing (within 30 m).

A crossing mapped as unmarked or informal is not protection. Nor is one with no type, or
mapped only as a refuge island, unless its `crossing_ref` (e.g. zebra) or
`crossing:markings` tag says it is marked.

The count leaves out crossings the street-centreline network cannot see: a child who
walks along a busy road and has to change sides, roundabouts, the mouth of a busy road
that ends, and a mid-block crossing that is not on the mapped path network. It also
leaves out, by rule, a child who arrives or leaves along one busy road and crosses another
at that junction; counting those gives 8.3% (last row of the table below).

The 63% figure (children who cross unprotected or walk the full length of at least one
busy-road segment) leaves out children whose only contact with a busy road is a protected
crossing or the segment their home or school stands on.

## Sensitivity

Changing one rule at a time (`outputs/route_sensitivity.json`):

| Rule changed | Share of children |
|---|---|
| As published | 6.7% |
| An OpenStreetMap crossing protects within 30 m, not 20 m | 6.5% |
| ... within 50 m | 6.1% |
| A crossing mapped with no type counts as protection | 6.1% |
| A marked crossing on any nearby road counts, not only on a busy road | 6.2% |
| Variable school-zone limits count at their permanent value, not the low one | 7.7% |
| An Auckland Transport asset protects within 50 m, not 30 m | 6.5% |
| Tertiary roads are not arterials | 2.7% |
| Any public road at 60 km/h or more is busy, not 70 | 6.7% |
| Crossing one busy road while walking along another also counts | 8.3% |

Lowering the speed for a non-arterial road to count as busy can lower the share: a street
that becomes busy is then walked along rather than crossed. The crossing geometry and the
shortest-walk assumption are not varied.

## Hotspots

Graph nodes count as one crossing point when each lies within 30 m of another of them (so
a chain of nodes can be longer than 30 m); the point carries the largest node count, not
the sum. 155 points lie on the
shortest walk of 20 or more children (`outputs/route_overview.json`); the 200 busiest are
in `outputs/route_unprotected_crossings.csv`. Its `osm_evidence` column records what
OpenStreetMap has on the busy road at each: at 141 of the 200 an **unmarked** crossing, at
14 a crossing of no stated type, and at 45 nothing (a crossing mapped over the side street
does not count here). 48 had a pedestrian or cyclist crash within 30 m since 2016.

A crossing missing from both OpenStreetMap and Auckland Transport's register may still
exist on the street, so each hotspot needs a site check.

## Desk check from the air

Each of the 40 busiest crossing points was checked on Auckland Council's 2024-25 urban
aerial imagery (about 7 cm), within the same 30 m radius
(`outputs/route_hotspot_aerial_check.csv`):

| What the imagery shows | Points | Children (est.) |
|---|---|---|
| No crossing provision on the busy road | 21 | 2,900 |
| A pedestrian refuge or splitter island only | 16 | 1,900 |
| A raised table without zebra stripes | 2 | 160 |
| A zebra crossing | 1 | 150 |

- The zebra (Tripoli Road, Tāmaki School) is in OpenStreetMap as a marked crossing 27 m
  from where the shortest walk crosses, just beyond the 20 m within which a crossing
  counts as protecting a point.
- The two raised tables are mapped as unmarked crossings; neither has an Auckland
  Transport school patrol or kea crossing sign within 30 m.
- At five points (Goldfinch Rise, The Avenue, Picasso Drive, Luanda Drive, Ellerton Road)
  the busy road crossed is the arm of a junction with a wider road, and the verdict is for
  that arm: each has a splitter or median island at its mouth. At Ellerton Road a
  signalised crossing lies about 30 m away, but over the wider road, not over the arm.
- At two more points a zebra lies 40-47 m away, outside the radius: on the
  ground some children may walk the extra distance to use it, which the shortest-walk
  model does not assume.
- A refuge lets a child cross one direction of traffic at a time but gives no priority
  over cars, so it is not counted as protection.

This is a check from above, not a site visit: signals are hard to see in aerial images,
and anything built since the imagery was flown is missed. The table is made by hand and
must be redone if the list of hotspots changes.

## Repeating the results

The public services serve current data (addresses weekly, the Schools Directory nightly,
OpenStreetMap continuously), so a rebuild will give slightly different numbers. Even from
the same input files the route tables can differ slightly between machines: one rerun
moved 9 of about 11,400 children and one crossing point, with the shares unchanged. The
cause was not traced. Two ties that the sort algorithm used to settle now follow a rule
(speed zones that cover a segment equally, and hotspots with equal counts); an address
equally near two streets at a junction was tested and does not change the tables.
