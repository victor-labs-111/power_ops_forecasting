"""Offline batch replay: run the daily job for every issue date of a period.

    python replay.py --period val  --sites val  --store store/val.sqlite  --no-gate --no-intervals
    python replay.py --period test --sites test train --store store/test.sqlite

Each issue sees only what had arrived by 18:00 on its day. Run summaries
go to results/runlog_<name>.jsonl (one line per issue).
"""
import argparse
import json
import time

import numpy as np

from dayahead import config as C
from dayahead.arrays import Feeds
from dayahead.data import date_of, day_index, load_archive
from dayahead.model import load
from dayahead.service import run_issue
from dayahead.store import Store

NO_INTERVALS = {"model": {"lo": [0.0] * 24, "hi": [0.0] * 24}, "baseline": {"lo": [0.0] * 24, "hi": [0.0] * 24}}


def load_json(name):
    with open(C.CONFIGS / name) as f:
        return json.load(f)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--period", required=True, choices=list(C.PERIODS))
    ap.add_argument("--sites", nargs="+", required=True, help="splits whose sites to run (train / val / test)")
    ap.add_argument("--store", required=True)
    ap.add_argument("--no-gate", action="store_true")
    ap.add_argument("--no-intervals", action="store_true")
    ap.add_argument("--name", default=None)
    args = ap.parse_args()

    tel, wx, meters = load_archive()
    feeds = Feeds(tel, wx, meters[meters.split.isin(args.sites)])
    booster = load()
    intervals = NO_INTERVALS if args.no_intervals else load_json("intervals.json")
    gate_cfg = None if args.no_gate else load_json("gate.json")
    C.STORE.mkdir(exist_ok=True)
    store = Store(args.store)
    a, b = C.PERIODS[args.period]
    name = args.name or f"{args.period}_{'_'.join(args.sites)}"
    log_path = C.RESULTS / f"runlog_{name}.jsonl"
    t0 = time.time()
    with open(log_path, "w") as log:
        for D in range(day_index(a), day_index(b) + 1):
            run = run_issue(feeds, booster, store, date_of(D), intervals, gate_cfg)
            log.write(json.dumps({k: run[k] for k in ("run_id", "target_date", "counts", "alerts", "gate")}) + "\n")
    print(f"{name}: {day_index(b) - day_index(a) + 1} issues, {len(feeds.meters)} meters, "
          f"{time.time() - t0:.0f}s, duplicate keys: {store.duplicate_keys()}")
    store.close()


if __name__ == "__main__":
    main()
