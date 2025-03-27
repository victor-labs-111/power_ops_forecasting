"""Freeze the interval widths and the site gate on the VALIDATION sites.

    python replay.py --period val --sites val --store store/val.sqlite --no-gate --no-intervals
    python tune_on_val.py

Intervals: split-conformal per horizon. r = (actual - point) / scale on the
validation sites; the 10% and 90% quantiles of r, separately for model and
baseline forecasts, give an 80% interval point + scale * q.
Gate: grid over window W and margin, scored by the mean of per-site nMAE
of the gated forecast; "no gate" and "always baseline" are in the table too.
Writes configs/intervals.json, configs/gate.json, results/gate_tuning.csv.
"""
import itertools
import json
import sqlite3

import numpy as np
import pandas as pd

from dayahead import config as C
from dayahead.data import day_index, load_archive
from dayahead.gate import decide

WINDOWS = (7, 14, 28)
MARGINS = (0.0, 0.1, 0.2)
MIN_POINTS = 200


def load_val(path):
    con = sqlite3.connect(path)
    cand = pd.read_sql("SELECT * FROM candidates", con)
    st = pd.read_sql("SELECT issue_date, meter_id, site_id, scale, status FROM issue_status", con)
    con.close()
    tel, _, _ = load_archive()
    act = tel[tel.meter_id.isin(st.meter_id.unique())][["meter_id", "hour", "kwh"]]
    df = cand.merge(st, on=["issue_date", "meter_id"]).merge(
        act.rename(columns={"hour": "target_hour", "kwh": "actual"}), on=["meter_id", "target_hour"], how="left")
    df["h"] = df.target_hour % 24
    df["D"] = df.issue_date.map(day_index)
    return df


def conformal(df, col):
    ok = df[col].notna() & df.actual.notna() & (df.scale > 0)
    r = ((df.actual - df[col]) / df.scale)[ok]
    q = r.groupby(df.h[ok]).quantile([(1 - C.INTERVAL_LEVEL) / 2, (1 + C.INTERVAL_LEVEL) / 2]).unstack()
    return {"lo": q.iloc[:, 0].round(5).tolist(), "hi": q.iloc[:, 1].round(5).tolist(), "n": int(ok.sum())}


def gated_forecast(df, cfg):
    """Per (site, issue) decision from that site's own past candidates."""
    out = df.model.where(df.model.notna(), df.baseline).copy()        # ungated: model, else fallback
    if cfg is None:
        return out, 0
    if cfg == "always_baseline":
        return df.baseline.copy(), df.D.nunique() * df.site_id.nunique()
    n_gated = 0
    for site, g in df.groupby("site_id"):
        by_d = {d: x for d, x in g.groupby("D")}
        for D in sorted(by_d):
            past = [by_d[d] for d in range(D - cfg["window_days"] - 1, D - 1) if d in by_d]
            if not past:
                continue
            p = pd.concat(past)
            dec = decide(p.model.values, p.baseline.values, p.actual.values, cfg)
            if dec["use_baseline"]:
                idx = by_d[D].index
                out.loc[idx] = df.baseline.loc[idx]
                n_gated += 1
    return out, n_gated


def site_nmae(df, pred):
    ok = pred.notna() & df.actual.notna()
    e = (pred - df.actual).abs()[ok].groupby(df.site_id[ok]).sum() / df.actual[ok].groupby(df.site_id[ok]).sum()
    return e


def main():
    df = load_val(str(C.STORE / "val.sqlite"))
    intervals = {"level": C.INTERVAL_LEVEL, "fitted_on": "validation sites, val period",
                 "model": conformal(df, "model"), "baseline": conformal(df, "baseline")}
    with open(C.CONFIGS / "intervals.json", "w") as f:
        json.dump(intervals, f, indent=2)

    rows = []
    settings = [("no_gate", None), ("always_baseline", "always_baseline")]
    settings += [(f"W{w}_m{m}", {"window_days": w, "margin": m, "min_points": MIN_POINTS})
                 for w, m in itertools.product(WINDOWS, MARGINS)]
    for name, cfg in settings:
        pred, n_gated = gated_forecast(df, cfg)
        e = site_nmae(df, pred)
        rows.append({"setting": name, "mean_site_nmae": e.mean(), "site_issue_gated": n_gated,
                     **{f"nmae_{s}": v for s, v in e.items()}})
        print(rows[-1])
    tab = pd.DataFrame(rows)
    tab.to_csv(C.RESULTS / "gate_tuning.csv", index=False, float_format="%.4f")
    best = tab[tab.setting.str.startswith("W")].sort_values("mean_site_nmae").iloc[0]
    noga = tab.set_index("setting").loc["no_gate", "mean_site_nmae"]
    w, m = best.setting[1:].split("_m")
    gate = {"window_days": int(w), "margin": float(m), "min_points": MIN_POINTS,
            "val_mean_site_nmae": float(best.mean_site_nmae), "val_mean_site_nmae_no_gate": float(noga),
            "rule": "lowest mean per-site nMAE on validation sites over the val period"}
    with open(C.CONFIGS / "gate.json", "w") as f:
        json.dump(gate, f, indent=2)
    print(json.dumps(gate, indent=2))


if __name__ == "__main__":
    main()
