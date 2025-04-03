"""Outage drill on a copy of the test store.

    python drill.py

Scenarios for one issue (default 2017-10-10, a Tuesday):
  1 rerun      the same live issue twice -> no duplicate keys, identical rows
  2 outage     a site's telemetry stops for 4 days before the issue -> fallback;
               then the backfill arrives and a restated rerun uses it
  3 lost       one meter's readings for 30 days never arrive -> explicit failure
  4 weather    a site's weather feed is down -> schedule still issued, flagged
  5 schema     a negative reading arrives -> alert, value ignored
  6 clock      schedules around the autumn clock changes have 24 hours each
Writes results/drill_report.json and store/drill.sqlite.
"""
import copy
import hashlib
import json
import shutil
import sqlite3

import numpy as np

from dayahead import config as C
from dayahead.arrays import Feeds
from dayahead.data import day_index, load_archive
from dayahead.model import load
from dayahead.service import run_issue
from dayahead.store import Store
from replay import load_json

ISSUE = "2017-10-10"
OUTAGE_SITE, WEATHER_SITE, LOST_METER_SITE = "Hog", "Lamb", "Panther"


def schedule_rows(store, issue, meters=None):
    q = "SELECT * FROM schedules WHERE issue_date = ? ORDER BY meter_id, target_hour"
    rows = store.con.execute(q, (issue,)).fetchall()
    return [r for r in rows if meters is None or r[1] in meters]


def statuses(store, issue, meters):
    q = "SELECT meter_id, status, method, reason, weather_missing FROM issue_status WHERE issue_date = ?"
    return [r for r in store.con.execute(q, (issue,)).fetchall() if r[0] in meters]


def digest(rows):
    return hashlib.sha256(json.dumps([list(r) for r in rows]).encode()).hexdigest()[:16]


def main():
    tel, wx, meters = load_archive()
    base_feeds = Feeds(tel, wx, meters[meters.split.isin(["train", "test"])])
    booster = load()
    intervals, gate = load_json("intervals.json"), load_json("gate.json")
    shutil.copy(C.STORE / "test.sqlite", C.STORE / "drill.sqlite")
    store = Store(C.STORE / "drill.sqlite")
    D = day_index(ISSUE)
    live = D * 24 + C.ISSUE_HOUR
    m = base_feeds.meters
    report = {"issue_date": ISSUE, "live_as_of_hour": live}

    # 1. rerun twice
    r1 = run_issue(base_feeds, booster, store, ISSUE, intervals, gate)
    d1 = digest(schedule_rows(store, ISSUE))
    r2 = run_issue(base_feeds, booster, store, ISSUE, intervals, gate)
    d2 = digest(schedule_rows(store, ISSUE))
    n_rows = store.con.execute("SELECT COUNT(*) FROM schedules WHERE issue_date = ?", (ISSUE,)).fetchone()[0]
    report["1_rerun"] = {"counts": r2["counts"], "schedule_rows": n_rows,
                         "expected_rows": 24 * (r2["counts"]["success"] + r2["counts"]["fallback"] + r2["counts"]["gated"]),
                         "duplicate_keys": store.duplicate_keys(), "identical_rows": d1 == d2, "digest": d2}

    # 2. telemetry outage for a site, then backfill and restated rerun
    feeds = copy.deepcopy(base_feeds)
    rows = np.flatnonzero(m.site_id.values == OUTAGE_SITE)
    hrs = slice((D - 4) * 24, D * 24 + 17)
    restore_at = (D + 1) * 24 + 9                       # backfill lands at 09:00 the next morning
    feeds.Ya[np.ix_(rows, np.arange(hrs.start, hrs.stop))] = restore_at
    ids = set(m.meter_id.values[rows])
    r_live = run_issue(feeds, booster, store, ISSUE, intervals, gate)
    st_live = statuses(store, ISSUE, ids)
    live_rows = schedule_rows(store, ISSUE, ids)
    rr = run_issue(feeds, booster, store, ISSUE, intervals, gate, as_of_hour=restore_at, kind="restated")
    st_rest = statuses(store, ISSUE, ids)
    rest_rows = schedule_rows(store, ISSUE, ids)
    act = base_feeds.Y[rows][:, (D + 1) * 24:(D + 2) * 24]
    mae = lambda rs: float(np.nanmean(np.abs(np.array([r[4] for r in rs]).reshape(len(rows), 24) - act)))
    runs = store.con.execute("SELECT run_id, kind, counts FROM runs WHERE issue_date = ?", (ISSUE,)).fetchall()
    report["2_outage_and_restated_rerun"] = {
        "site": OUTAGE_SITE, "meters": len(rows), "missing_hours": [hrs.start, hrs.stop - 1], "restored_at_hour": restore_at,
        "live": {"status": sorted({s[1] for s in st_live}), "example_reason": st_live[0][3],
                 "alerts_for_site": sorted({a["type"] for a in r_live["alerts"] if a.get("meter") in ids}),
                 "n_alerts_for_site": sum(a.get("meter") in ids for a in r_live["alerts"]),
                 "mae_kwh_vs_actual": mae(live_rows)},
        "restated": {"status": sorted({s[1] for s in st_rest}), "run_id": rr["run_id"], "mae_kwh_vs_actual": mae(rest_rows)},
        "runs_logged_for_issue": [list(r) for r in runs],
        "rows_after_restated": len(rest_rows), "duplicate_keys": store.duplicate_keys(),
    }

    # 3. one meter loses 30 days for good -> explicit failure
    feeds = copy.deepcopy(base_feeds)
    i = int(np.flatnonzero(m.site_id.values == LOST_METER_SITE)[0])
    feeds.Ya[i, (D - 30) * 24:(D + 1) * 24] = np.iinfo(np.int32).max
    run_issue(feeds, booster, store, ISSUE, intervals, gate)
    st = statuses(store, ISSUE, {m.meter_id[i]})[0]
    report["3_lost_feed"] = {"meter": m.meter_id[i], "status": st[1], "reason": st[3],
                             "schedule_rows": len(schedule_rows(store, ISSUE, {m.meter_id[i]}))}

    # 4. weather feed down for a site (two days)
    feeds = copy.deepcopy(base_feeds)
    s = feeds.site_pos[WEATHER_SITE]
    feeds.Ta[s, (D - 1) * 24:(D + 1) * 24] = np.iinfo(np.int32).max
    r = run_issue(feeds, booster, store, ISSUE, intervals, gate)
    ids = set(m.meter_id.values[m.site_id.values == WEATHER_SITE])
    st = statuses(store, ISSUE, ids)
    report["4_weather_outage"] = {"site": WEATHER_SITE, "status": sorted({x[1] for x in st}),
                                  "weather_missing_flag": sorted({x[4] for x in st}),
                                  "alerts": [a for a in r["alerts"] if a.get("site") == WEATHER_SITE]}

    # 5. a negative reading in the feed
    feeds = copy.deepcopy(base_feeds)
    j = int(np.flatnonzero(m.site_id.values == "Bull")[0])
    feeds.Y[j, D * 24 + 10] = -5.0
    r = run_issue(feeds, booster, store, ISSUE, intervals, gate)
    report["5_schema"] = {"alerts": [a for a in r["alerts"] if a["type"] == "negative_reading"],
                          "status": statuses(store, ISSUE, {m.meter_id[j]})[0][1]}

    # back to the clean state for this issue
    run_issue(base_feeds, booster, store, ISSUE, intervals, gate)
    report["final_digest_matches_first_run"] = digest(schedule_rows(store, ISSUE)) == d1

    # 6. clock changes in the test period (US 2017-11-05, UK 2017-10-29)
    con = sqlite3.connect(C.STORE / "test.sqlite")
    clock = {}
    for issue, target, sites in (("2017-11-04", "2017-11-05", ("Hog", "Rat", "Swan")),
                                 ("2017-10-28", "2017-10-29", ("Lamb", "Robin", "Wolf"))):
        q = """SELECT s.meter_id, COUNT(*), COUNT(DISTINCT s.target_hour), MIN(s.target_hour), MAX(s.target_hour)
               FROM schedules s JOIN issue_status i USING (issue_date, meter_id)
               WHERE s.issue_date = ? AND i.site_id IN (%s) GROUP BY s.meter_id""" % ",".join("?" * len(sites))
        res = con.execute(q, (issue, *sites)).fetchall()
        t0 = (day_index(target)) * 24
        clock[target] = {"sites": sites, "schedules": len(res),
                         "all_24_distinct_hours": all(n == 24 and k == 24 and lo == t0 and hi == t0 + 23 for _, n, k, lo, hi in res),
                         "note": "fixed clock: the wall-clock day had 25 hours, the data and the schedule have 24"}
    con.close()
    report["6_clock"] = clock
    store.close()
    with open(C.RESULTS / "drill_report.json", "w") as f:
        json.dump(report, f, indent=2, default=str)
    print(json.dumps(report, indent=2, default=str))


if __name__ == "__main__":
    main()
