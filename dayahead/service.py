"""One day-ahead issue: read the feeds as they stood at the issue time,
check them, build features, choose model / gated baseline / fallback /
failure per meter, add intervals and write the schedule.

Decision per meter (in this order):
  failed      no reading at all in the last 28 days -> a status row, no
              schedule values
  fallback    less than half of the last 7 days arrived, or the meter read
              0 kWh for 28 days (no scale for the model) -> seasonal baseline
  gated       the meter's site is gated to the baseline (see gate.py)
  model       pooled LightGBM
Missing weather never blocks a schedule: the model takes NaN weather
features, the status row records weather_missing.
"""
import numpy as np

from . import config as C
from .data import date_of, day_index
from .features import HISTORY_DAYS, LAST_METER_HOUR, LAST_WEATHER_HOUR, build
from .gate import gate_decisions
from .model import eligible, predict


def check_feeds(Y, T, meter_ids, site_ids, issue_day, offset):
    """Schema / plausibility checks on what arrived. Returns alerts and the
    cleaned arrays (negative readings become NaN)."""
    alerts = []
    if Y.shape[1] != T.shape[1]:
        alerts.append({"type": "schema", "msg": "meter and weather windows differ"})
    neg = np.nan_to_num(Y, nan=0) < 0
    if neg.any():
        for i in np.flatnonzero(neg.any(1)):
            alerts.append({"type": "negative_reading", "meter": meter_ids[i], "n": int(neg[i].sum())})
        Y = np.where(neg, np.nan, Y)
    # the issue day itself: every hour up to the cutoff should be there
    d0 = issue_day * 24 - offset
    today = Y[:, d0:d0 + LAST_METER_HOUR + 1]
    for i in np.flatnonzero(np.isnan(today).all(1)):
        alerts.append({"type": "meter_feed_missing_today", "meter": meter_ids[i]})
    for s in np.flatnonzero(np.isnan(T[:, d0:d0 + LAST_WEATHER_HOUR + 1]).all(1)):
        alerts.append({"type": "weather_feed_missing_today", "site": site_ids[s]})
    return alerts, Y


def run_issue(feeds, booster, store, issue_date, intervals, gate_cfg=None, as_of_hour=None, kind="live",
              rows=None):
    """Produce and store the schedule for D+1 issued at 18:00 on `issue_date`."""
    D = day_index(issue_date)
    live_hour = D * 24 + C.ISSUE_HOUR
    as_of_hour = live_hour if as_of_hour is None else as_of_hour
    rows = np.arange(len(feeds.meters)) if rows is None else np.asarray(rows)
    meter_ids = feeds.meters.meter_id.values[rows]
    site_of = feeds.meters.site_id.values[rows]
    offset = max(0, (D - HISTORY_DAYS) * 24)
    end = (D + 1) * 24                                   # nothing from the target day is read
    Y, T, ms = feeds.as_of(as_of_hour, offset, end, rows)
    alerts, Y = check_feeds(Y, T, meter_ids, feeds.sites, D, offset)

    f = build(Y, T, ms, np.array([D]), offset=offset)
    model = predict(booster, f)[0]                       # (M, 24), NaN where not eligible
    base = f["baseline"][0]
    ok_model = eligible(f)[0]
    gate = gate_decisions(store, gate_cfg, D, meter_ids, site_of, feeds, as_of_hour) if gate_cfg else {}

    run_id = f"{issue_date}/{kind}/{as_of_hour}"
    sched, status, cand = [], [], []
    counts = {"success": 0, "fallback": 0, "gated": 0, "failed": 0}
    d_target = date_of(D + 1)
    d0 = D * 24 - offset
    wx_missing = np.isnan(T[ms][:, d0:d0 + LAST_WEATHER_HOUR + 1]).all(1)  # no weather at all on the issue day
    for i, m in enumerate(meter_ids):
        # the baseline always exists when the 28-day scale does (it is its last resort)
        if np.isnan(f["scale"][0, i]):
            method, point, reason = None, None, "no readings in the last 28 days"
        elif not ok_model[i]:
            why = ("28-day mean is 0 kWh" if f["scale"][0, i] == 0
                   else f"only {f['cov7'][0, i]:.0%} of the last 7 days arrived")
            method, point, reason = "fallback", base[i], why
        elif gate.get(site_of[i], {}).get("use_baseline"):
            method, point, reason = "gated", base[i], gate[site_of[i]]["reason"]
        else:
            method, point, reason = "model", model[i], None
        st = {"model": "success", "fallback": "fallback", "gated": "gated", None: "failed"}[method]
        counts[st] += 1
        status.append((issue_date, m, site_of[i], st, method, reason, int(wx_missing[i]), _f(f["scale"][0, i]), run_id))
        cand += [(issue_date, m, (D + 1) * 24 + h, _f(model[i, h]), _f(base[i, h])) for h in range(24)]
        if method is None:
            continue
        kind_q = "model" if method == "model" else "baseline"
        q_lo, q_hi = np.array(intervals[kind_q]["lo"]), np.array(intervals[kind_q]["hi"])
        sc = f["scale"][0, i]
        lo = np.clip(point + sc * q_lo, 0, None)
        hi = np.clip(point + sc * q_hi, 0, None)
        sched += [(issue_date, m, (D + 1) * 24 + h, 24 - C.ISSUE_HOUR + h,   # horizon = hours after the issue
                   float(point[h]), float(lo[h]), float(hi[h]), method, run_id) for h in range(24)]
    run = {"run_id": run_id, "as_of_hour": int(as_of_hour), "kind": kind, "counts": counts,
           "alerts": alerts, "gate": {s: g for s, g in gate.items()}, "target_date": d_target}
    store.write_issue(issue_date, list(meter_ids), sched, status, cand, run)
    return run


def _f(x):
    return None if x is None or np.isnan(x) else float(x)
