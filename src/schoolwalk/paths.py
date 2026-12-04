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

# Distance bands in metres (see README): 1.3 and 2.3 km are the distance quartile
# boundaries of Ikeda et al. (2018), where the odds of active travel are about a third
# of the nearest quartile's from 1.3 km and near zero from 2.3 km; 3.2 km is the
# distance in the Ministry's Years 1-8 school transport rule.
BANDS_M = (1300, 2300, 3200)

USER_AGENT = "akl-school-walk/0.1 (open research script)"

