"""Score the test replay.

    python evaluate.py --store store/test.sqlite

familiar = training sites (seen in training, later dates); unseen = test sites.
Every expected (issue, meter) is counted: success / fallback / gated /
failed / missing (no status row at all), whether or not an error can be
computed. Errors use the final readings; schedule hours without a reading
are counted as unscored.
"""
import argparse
import json
import sqlite3

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from dayahead import config as C
from dayahead.data import date_of, day_index, load_archive


def load(path):
    con = sqlite3.connect(path)
    sched = pd.read_sql("SELECT * FROM schedules", con)
    st = pd.read_sql("SELECT * FROM issue_status", con)
    cand = pd.read_sql("SELECT * FROM candidates", con)
    con.close()
    return sched, st, cand


def errors(df, pred="point"):
    e = df[pred] - df.actual
    out = {"n": len(df), "mae_kwh": e.abs().mean(), "signed_error_kwh": e.mean(),
           "nmae": e.abs().sum() / df.actual.sum()}
    if "lo" in df and pred == "point":
        out["coverage"] = ((df.actual >= df.lo) & (df.actual <= df.hi)).mean()
        out["width_kwh"] = (df.hi - df.lo).mean()
        out["width_rel"] = (df.hi - df.lo).sum() / df.actual.sum()
    return pd.Series(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--store", default=str(C.STORE / "test.sqlite"))
    ap.add_argument("--period", default="test")
    args = ap.parse_args()

    tel, _, meters = load_archive()
    sched, st, cand = load(args.store)
    group = {"train": "familiar", "test": "unseen", "val": "validation"}
    meters["group"] = meters.split.map(group)
    run_meters = meters[meters.meter_id.isin(st.meter_id.unique())]
    act = tel[["meter_id", "hour", "kwh"]].rename(columns={"hour": "target_hour", "kwh": "actual"})

    # --- reliability: every expected schedule counted
    a, b = C.PERIODS[args.period]
    expected = pd.MultiIndex.from_product([[date_of(d) for d in range(day_index(a), day_index(b) + 1)],
                                           run_meters.meter_id], names=["issue_date", "meter_id"]).to_frame(index=False)
    rel = expected.merge(st[["issue_date", "meter_id", "status"]], how="left").fillna({"status": "missing"})
    rel = rel.merge(meters[["meter_id", "site_id", "group"]])
    counts = rel.pivot_table(index=["group", "site_id"], columns="status", values="meter_id", aggfunc="count",
                             fill_value=0)
    for col in ("success", "fallback", "gated", "failed", "missing"):
        if col not in counts:
            counts[col] = 0
    counts = counts[["success", "fallback", "gated", "failed", "missing"]]
    counts["expected"] = counts.sum(1)
    sched_hours = sched.groupby(["issue_date", "meter_id"]).size()
    counts.to_csv(C.RESULTS / "status_counts.csv")

    # --- errors
    s = sched.merge(act, on=["meter_id", "target_hour"], how="left").merge(meters[["meter_id", "site_id", "group"]])
    unscored = int(s.actual.isna().sum())
    s = s[s.actual.notna()]
    by_site = s.groupby(["group", "site_id"]).apply(errors, include_groups=False)
    by_hor = s.groupby(["group", "horizon"]).apply(errors, include_groups=False)
    by_method = s.groupby(["group", "method"]).apply(errors, include_groups=False)
    by_site.to_csv(C.RESULTS / "errors_by_site.csv", float_format="%.4f")
    by_hor.to_csv(C.RESULTS / "errors_by_horizon.csv", float_format="%.4f")
    site_hor = s.groupby(["site_id", "horizon"]).apply(errors, include_groups=False)
    site_hor.to_csv(C.RESULTS / "errors_by_site_horizon.csv", float_format="%.4f")

    # --- served forecast vs. always-model vs. always-baseline, on the same scored hours
    c = cand.merge(act, on=["meter_id", "target_hour"], how="inner").merge(meters[["meter_id", "site_id", "group"]])
    c = c.merge(s[["issue_date", "meter_id", "target_hour", "point"]], how="inner")
    both = c[c.model.notna()]
    comp = both.groupby(["group", "site_id"]).apply(lambda g: pd.Series({
        "hours": len(g), "served_nmae": (g.point - g.actual).abs().sum() / g.actual.sum(),
        "model_nmae": (g.model - g.actual).abs().sum() / g.actual.sum(),
        "baseline_nmae": (g.baseline - g.actual).abs().sum() / g.actual.sum()}), include_groups=False)
    comp["baseline_better"] = comp.baseline_nmae < comp.model_nmae
    comp.to_csv(C.RESULTS / "model_vs_baseline_by_site.csv", float_format="%.4f")

    summary = {
        "period": C.PERIODS[args.period], "issues": int(expected.issue_date.nunique()),
        "reliability": rel.groupby(["group", "status"]).size().unstack(fill_value=0).to_dict("index"),
        "schedules_with_24_hours": bool((sched_hours == 24).all()),
        "scored_hours": int(len(s)), "unscored_hours_no_reading": unscored,
        "by_group": s.groupby("group").apply(errors, include_groups=False).round(4).to_dict("index"),
        "by_group_method": {f"{g}/{m}": v for (g, m), v in by_method.round(4).to_dict("index").items()},
        "model_vs_baseline": comp.round(4).reset_index().to_dict(orient="records"),
    }
    with open(C.RESULTS / "eval_summary.json", "w") as f:
        json.dump(summary, f, indent=2, default=float)

    fig, ax = plt.subplots(1, 2, figsize=(10, 3.8))
    for g, d in by_hor.reset_index().groupby("group"):
        ax[0].plot(d.horizon, d.nmae, marker="o", ms=3, label=g)
        ax[1].plot(d.horizon, d.coverage, marker="o", ms=3, label=g)
    ax[0].set_xlabel("hours after issue (18:00)")
    ax[0].set_ylabel("nMAE")
    ax[1].axhline(C.INTERVAL_LEVEL, color="grey", ls="--", lw=0.8)
    ax[1].set_xlabel("hours after issue (18:00)")
    ax[1].set_ylabel("80% interval coverage")
    ax[0].legend()
    fig.tight_layout()
    fig.savefig(C.RESULTS / "errors_by_horizon.png", dpi=120)

    print(counts.to_string())
    print(by_site.round(3).to_string())
    print(comp.round(3).to_string())
    print(json.dumps({k: summary[k] for k in ("reliability", "scored_hours", "unscored_hours_no_reading", "by_group")},
                     indent=1, default=float))


if __name__ == "__main__":
    main()
