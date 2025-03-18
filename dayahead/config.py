"""Paths and settings."""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BDG2 = Path(os.environ.get("BDG2_DIR", ROOT / "data" / "bdg2"))
ARCHIVE = ROOT / "archive"        # feed archives built by prepare_data.py (git-ignored)
RESULTS = ROOT / "results"
MANIFESTS = ROOT / "manifests"

# clock: BDG2 timestamps are a fixed local clock, 24 hours every day
# (no DST jumps in the meter files). Day d = hours d*24 .. d*24+23.
START = "2016-01-01"
N_HOURS = 17544

# issue: 18:00 local on day D, schedule for the 24 hours of D+1
ISSUE_HOUR = 18
# a reading stamped t covers [t, t+1h) and reaches us 1 h after that,
# so at 18:00 the newest reading is the one stamped 16:00
TELEMETRY_DELAY_H = 2
# observed weather for hour t is available at t+1h
WEATHER_DELAY_H = 1

# meters per site (picked by hash, >= MIN_COVERAGE non-missing in each year the split uses)
METERS_PER_SITE = 20
MIN_COVERAGE = 0.7

def site_split():
    with open(MANIFESTS / "site_split.json") as f:
        return json.load(f)


def reserved_sites():
    return set(site_split()["reserved_project12"])
