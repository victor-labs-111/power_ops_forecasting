"""Site gate: send a site to the seasonal baseline when, over its recent
past, the baseline beat the model.

At issue D the service looks back at its own candidate forecasts (model and
baseline, both stored every day) for the issues D-W-1 .. D-2, whose target
days are fully observed by 18:00 on D, and compares them with the readings
that had arrived by then. The site uses the baseline if

    baseline_MAE < (1 - margin) * model_MAE   and   at least min_points pairs.

W, margin and min_points are frozen on the validation sites
(tune_on_val.py -> configs/gate.json).
"""
import numpy as np

from .data import date_of


def window_issues(D, window_days):
    return [date_of(d) for d in range(D - window_days - 1, D - 1)]


def decide(model, baseline, actual, cfg):
    """Arrays of matched past pairs for one site -> decision dict."""
    ok = ~np.isnan(model) & ~np.isnan(baseline) & ~np.isnan(actual)
    n = int(ok.sum())
    if n < cfg["min_points"]:
        return {"use_baseline": False, "n": n, "reason": f"only {n} past pairs, keep the model"}
    em = float(np.abs(model[ok] - actual[ok]).sum())
    eb = float(np.abs(baseline[ok] - actual[ok]).sum())
    use = eb < (1 - cfg["margin"]) * em
    tot = float(actual[ok].sum())
    out = {"use_baseline": bool(use), "n": n, "model_nmae": em / tot if tot else None,
           "baseline_nmae": eb / tot if tot else None}
    out["reason"] = (f"baseline nMAE {out['baseline_nmae']:.3f} vs model {out['model_nmae']:.3f} over the last "
                     f"{cfg['window_days']} days") if tot else "no load in window"
    return out


def gate_decisions(store, cfg, D, meter_ids, site_of, feeds, as_of_hour):
    """Decision per site for issue day D, from stored candidates and the
    readings available at as_of_hour."""
    issues = window_issues(D, cfg["window_days"])
    rows = store.candidates(issues, list(meter_ids))
    if not rows:
        return {s: {"use_baseline": False, "n": 0, "reason": "no past candidates"} for s in sorted(set(site_of))}
    pos = {m: i for i, m in enumerate(feeds.meters.meter_id)}
    site_by_meter = dict(zip(meter_ids, site_of))
    by_site = {}
    for issue, m, h, mod, base in rows:
        i = pos[m]
        a = feeds.Y[i, h] if feeds.Ya[i, h] <= as_of_hour else np.nan
        by_site.setdefault(site_by_meter[m], []).append(
            (np.nan if mod is None else mod, np.nan if base is None else base, a))
    out = {}
    for s in sorted(set(site_of)):        # sorted: run logs must not depend on hash order
        v = np.array(by_site.get(s, [(np.nan, np.nan, np.nan)]), float)
        out[s] = decide(v[:, 0], v[:, 1], v[:, 2], cfg)
    return out
