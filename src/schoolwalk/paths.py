"""Project paths and shared constants."""

import os
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DATA = Path(os.environ.get("SCHOOLWALK_DATA", REPO / "data"))
RAW = DATA / "raw"
MANUAL = RAW / "manual"  # files that must be downloaded by hand in a browser
INTERIM = DATA / "interim"
PROCESSED = DATA / "processed"
OUTPUTS = REPO / "outputs"

# Analysis CRS: NZGD2000 / New Zealand Transverse Mercator 2000.
CRS = "EPSG:2193"

# Distance bands in metres, from New Zealand evidence (see README):
# <=1.3 km active travel most likely; 1.3-2.3 km odds drop by about a third;
# >2.3 km active travel near zero; >=3.2 km Years 1-8 school transport threshold.
BANDS_M = (1300, 2300, 3200)

USER_AGENT = "akl-school-walk/0.1 (open research script)"

