"""Weight addresses by children and summarise by home zone.

Usage:
  uv run python -m schoolwalk.summary   # writes outputs/zone_summary.csv, outputs/overview.json, figures

Children per address: each SA1's primary-age children (2023 Census ages 5-9 plus
3/5 of ages 10-14, i.e. roughly 5-12) shared equally among the SA1's current
addresses. An approximation: it assumes children are spread evenly across an SA1's
addresses, and it counts units in a block as separate addresses.

Published outputs are by home zone only. Address-level results stay in data/.
"""

from __future__ import annotations

import json

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .distances import BAND_LABELS, latest
from .paths import CRS, INTERIM, MANUAL, OUTPUTS, PROCESSED

CREDIT = ("Zones: Ministry of Education (2 Oct 2026). Addresses: LINZ. Children: Stats NZ 2023 Census. "
          "Network: © OpenStreetMap contributors.")
MIN_CHILDREN = 20  # zones with fewer estimated children are not ranked


def spread(census: gpd.GeoDataFrame, addr: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Share each SA1's primary-age children equally among the addresses inside it."""
    census = census.copy()
    for c in ["pop_2023", "age_5_9", "age_10_14"]:
        census[c] = pd.to_numeric(census[c], errors="coerce").clip(lower=0).fillna(0)  # confidential cells < 0
    census["kids"] = census.age_5_9 + 0.6 * census.age_10_14
    census["sa1"] = census.sa1.astype(str)
    j = gpd.sjoin(addr[["address_id", "geometry"]], census[["sa1", "kids", "geometry"]], predicate="within")
    n = j.groupby("sa1").address_id.nunique()
    j["w_kids"] = j.kids / j.sa1.map(n)
    return j[["address_id", "sa1", "w_kids", "geometry"]]


def children_per_address() -> gpd.GeoDataFrame:
    census = gpd.read_parquet(latest("statsnz_census_sa1/*/census2023_sa1_age.parquet")).to_crs(CRS)
    addr = gpd.read_parquet(latest("linz_addresses/*/addresses_aoi.parquet")).to_crs(CRS)
    return spread(census, addr[addr.address_lifecycle.eq("Current")])


def nzdep() -> pd.Series:
    d = pd.read_excel(MANUAL / "NZDep2023_SA1.xlsx", sheet_name="NZDep2023_SA1")
    return d.set_index(d.SA12023_code.astype(str)).NZDep2023


def run() -> None:
    a = gpd.read_parquet(PROCESSED / "address_distances.parquet")
    w = children_per_address()
    a = a.merge(w[["address_id", "sa1", "w_kids"]], on="address_id", how="left", validate="many_to_one")
    a["w_kids"] = a.w_kids.fillna(0)
    a["nzdep"] = a.sa1.map(nzdep())

    ok = np.isfinite(a.d_zoned) & ~a.far_from_street
    print(f"addresses: {len(a):,}; excluded {(~ok).sum():,} (unreached or >150 m from a walkable street)")
    excluded = (~ok).groupby(a.SchoolID).sum()
    a = a[ok].copy()
    a["band"] = pd.Categorical(a.band, categories=BAND_LABELS)

    n_multi = int((a.address_id.value_counts() > 1).sum())
    zones = gpd.read_file(INTERIM / "zones.gpkg")
    g = a.groupby("SchoolID")
    s = pd.DataFrame({
        "addresses": g.size(),
        "addresses_excluded": excluded.reindex(g.size().index).fillna(0).astype(int),
        "children_est": g.w_kids.sum(),
        "median_walk_m": g.d_zoned.median(),
        "median_detour_ratio": g.apply(lambda x: (x.d_zoned / x.d_straight.clip(lower=50)).median()),
        "share_near_boundary": g.near_boundary.mean(),
        "nzdep_mean": g.apply(lambda x: np.average(x.nzdep.fillna(x.nzdep.mean()), weights=x.w_kids + 1e-9)),
    })
    for lab in BAND_LABELS:
        s[f"kids_share_{lab}"] = g.apply(lambda x, lab=lab: x.w_kids[x.band == lab].sum() / max(x.w_kids.sum(), 1e-9))
    for kind in ["zoned school", "overlapping zone", "open", "other zone"]:
        s[f"kids_share_nearest_{kind}"] = g.apply(
            lambda x, k=kind: x.w_kids[x.nearest_kind == k].sum() / max(x.w_kids.sum(), 1e-9))
    s = zones.set_index("SchoolID")[["Org_Name", "Org_Type", "flag_written_only", "flag_future_zone"]].join(s)
    d = pd.read_csv(latest("moe_schools/*/schools_directory.csv")).set_index("School_Id")
    s["urban_rural"] = d.Urban_Rural_Indicator.reindex(s.index)
    s["ranked"] = s.children_est >= MIN_CHILDREN

    OUTPUTS.mkdir(exist_ok=True)
    s.round(3).to_csv(OUTPUTS / "zone_summary.csv")

    # Overall figures count each address once. Where zones overlap, a family may
    # enrol at either school, so its nearest guaranteed school counts.
    a = a.sort_values("d_zoned").drop_duplicates("address_id")
    k = a.w_kids.sum()
    over = {
        "schools": int(len(s)),
        "addresses": int(len(a)),
        "addresses_in_two_or_more_zones": int(n_multi),
        "children_est": round(float(k)),
        "children_share_by_band": {lab: round(float(a.w_kids[a.band == lab].sum() / k), 3) for lab in BAND_LABELS},
        "children_est_by_band": {lab: round(float(a.w_kids[a.band == lab].sum())) for lab in BAND_LABELS},
        "children_share_nearest": {kd: round(float(a.w_kids[a.nearest_kind == kd].sum() / k), 3)
                                   for kd in ["zoned school", "open", "other zone"]},
        "children_share_near_boundary": round(float(a.w_kids[a.near_boundary].sum() / k), 3),
        "extra_walk_m_when_nearest_is_other_zone_median": round(float(
            (a.d_zoned - a.d_nearest)[a.nearest_kind == "other zone"].median())),
    }
    (OUTPUTS / "overview.json").write_text(json.dumps(over, indent=2))
    print(json.dumps(over, indent=2))
    figures(zones, s, a)


def figures(zones: gpd.GeoDataFrame, s: pd.DataFrame, a: pd.DataFrame) -> None:
    z = zones.set_index("SchoolID").join(s[["kids_share_<=1.3 km", "kids_share_2.3-3.2 km",
                                            "kids_share_nearest_other zone", "ranked", "urban_rural"]])
    z = z[z.ranked.fillna(False)]
    for col, title, fname in [
        ("kids_share_<=1.3 km", "Share of children within 1.3 km walk of their guaranteed school", "map_within_1300m.png"),
        ("kids_share_2.3-3.2 km", "Share of children 2.3-3.2 km away: walking rare, under the 3.2 km transport distance",
         "map_squeeze_band.png"),
        ("kids_share_nearest_other zone", "Share of children whose nearest school is another school's zone",
         "map_nearest_other_zone.png"),
    ]:
        fig, ax = plt.subplots(figsize=(8, 10))
        z.plot(column=col, ax=ax, cmap="viridis", legend=True, vmin=0, vmax=1, linewidth=0.2, edgecolor="white",
               legend_kwds={"shrink": 0.5, "label": "share of children"})
        ax.set_axis_off()
        ax.set_title(title, fontsize=10)
        fig.text(0.01, 0.01, "Auckland state primary schools with a home zone. " + CREDIT, fontsize=6)
        fig.savefig(OUTPUTS / fname, dpi=200, bbox_inches="tight")
        # Same map zoomed to the main urban area, where most children live.
        xmin, ymin, xmax, ymax = z[z.urban_rural == "Major urban area"].total_bounds
        ax.set_xlim(xmin, xmax)
        ax.set_ylim(ymin, ymax)
        fig.savefig(OUTPUTS / fname.replace(".png", "_urban.png"), dpi=200, bbox_inches="tight")
        plt.close(fig)

    fig, ax = plt.subplots(figsize=(6, 4))
    shares = [a.w_kids[a.band == lab].sum() / a.w_kids.sum() for lab in BAND_LABELS]
    ax.bar(BAND_LABELS, shares, color=["#1b7837", "#a6dba0", "#f1a340", "#b35806"])
    ax.set_ylabel("share of children")
    ax.set_title("Walking distance to the guaranteed school, Auckland", fontsize=10)
    for i, v in enumerate(shares):
        ax.text(i, v + 0.01, f"{v:.0%}", ha="center", fontsize=9)
    fig.text(0.01, -0.03, CREDIT, fontsize=5)
    fig.savefig(OUTPUTS / "bands.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    run()
