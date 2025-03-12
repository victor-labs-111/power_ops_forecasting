"""Split BDG2 sites into reserved / test / val / train BEFORE looking at any
meter data.

    python reserve_sites.py

Reads only the site_id column of metadata.csv. Sites are ordered by a salted
sha256 of their name (no data involved): the first 3 are reserved for the
independent final evaluation in project 12 and must never be loaded here,
the next 3 are capstone test sites, the next 3 validation sites, the rest
training sites. Writes manifests/site_split.json.
"""
import hashlib
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
SALT = "dayahead-ops/site-split/v1"
N_RESERVED, N_TEST, N_VAL = 3, 3, 3


def site_order(sites):
    return sorted(sites, key=lambda s: hashlib.sha256(f"{SALT}:{s}".encode()).hexdigest())


def main():
    meta = ROOT / "data/bdg2/data/metadata/metadata.csv"
    sites = sorted(pd.read_csv(meta, usecols=["site_id"]).site_id.unique())
    order = site_order(sites)
    split = {
        "reserved_project12": order[:N_RESERVED],
        "test": order[N_RESERVED:N_RESERVED + N_TEST],
        "val": order[N_RESERVED + N_TEST:N_RESERVED + N_TEST + N_VAL],
        "train": order[N_RESERVED + N_TEST + N_VAL:],
    }
    out = {"salt": SALT, "rule": "sites ordered by sha256(salt:site); first 3 reserved, next 3 test, next 3 val, rest train",
           "n_sites": len(sites), **{k: sorted(v) for k, v in split.items()}}
    (ROOT / "manifests").mkdir(exist_ok=True)
    with open(ROOT / "manifests/site_split.json", "w") as f:
        json.dump(out, f, indent=2)
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
