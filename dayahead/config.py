"""Paths and settings."""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BDG2 = Path(os.environ.get("BDG2_DIR", ROOT / "data" / "bdg2"))
RESULTS = ROOT / "results"
MANIFESTS = ROOT / "manifests"

# clock: BDG2 timestamps are a fixed local clock, 24 hours every day
# (no DST jumps in the meter files). Day d = hours d*24 .. d*24+23.
START = "2016-01-01"
N_HOURS = 17544


def site_split():
    with open(MANIFESTS / "site_split.json") as f:
        return json.load(f)


def reserved_sites():
    return set(site_split()["reserved_project12"])
