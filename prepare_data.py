"""Select meters, check the data and build the feed archives.

    python prepare_data.py

Reserved sites are never read (see dayahead/data.py). Writes
  manifests/meters.csv          selected meters with site and split
  archive/telemetry.parquet     meter_id, hour, kwh, available_at
  archive/weather.parquet       site_id, hour, air_temp, available_at
  results/data_checks.json      clock, gaps, units, DST evidence
"""
import hashlib
import json

import numpy as np
import pandas as pd

from dayahead import config as C
from dayahead.data import hour_index, read_meters, read_metadata, read_weather, site_of

SALT = "dayahead-ops/meter-pick/v1"
DST_SPRING = {"US": ["2016-03-13 02:00", "2017-03-12 02:00"], "Europe": ["2016-03-27 01:00", "2017-03-26 01:00"]}
DST_AUTUMN = {"US": ["2016-11-06 01:00", "2017-11-05 01:00"], "Europe": ["2016-10-30 01:00", "2017-10-29 01:00"]}


def pick_meters(clean, split):
    site_role = {s: role for role in ("train", "val", "test") for s in split[role]}
    years = clean.timestamp.dt.year
    cov = {y: clean[years == y].iloc[:, 1:].notna().mean() for y in (2016, 2017)}
    rows = []
    for site, role in sorted(site_role.items()):
        cands = sorted((c for c in clean.columns[1:] if site_of(c) == site),
                       key=lambda m: hashlib.sha256(f"{SALT}:{m}".encode()).hexdigest())
        # coverage is required in the years the split is used: training sites
        # are fitted on 2016 and scored in 2017, val/test sites only appear in
        # 2017 (Swan has no 2016 readings at all)
        years_needed = (2016, 2017) if role == "train" else (2017,)
        ok = [m for m in cands if all(cov[y][m] >= C.MIN_COVERAGE for y in years_needed)]
        for m in ok[:C.METERS_PER_SITE]:
            rows.append({"meter_id": m, "site_id": site, "split": role,
                         "coverage_2016": round(float(cov[2016][m]), 4), "coverage_2017": round(float(cov[2017][m]), 4)})
        print(f"{site:8s} {role:5s} {len(cands):4d} meters, {len(ok):4d} pass coverage, {min(len(ok), C.METERS_PER_SITE)} used")
    return pd.DataFrame(rows)


def clock_checks(raw, weather, tz):
    ts = raw.timestamp
    grid = pd.date_range(C.START, periods=C.N_HOURS, freq="h")
    out = {"meter_rows": len(ts), "expected_hours": C.N_HOURS, "meter_grid_complete": bool((ts.values == grid.values).all()),
           "meter_duplicate_hours": int(ts.duplicated().sum()), "per_site": {}}
    raw = raw.set_index("timestamp")
    for site in sorted({site_of(c) for c in raw.columns}):
        region = "US" if tz[site].startswith("US") else "Europe"
        cols = [c for c in raw.columns if site_of(c) == site]
        spring = []
        for t in DST_SPRING[region]:
            t = pd.Timestamp(t)
            v, prev = raw.loc[t, cols], raw.loc[t - pd.Timedelta("1h"), cols]
            spring.append({"hour": str(t), "missing": round(float(v.isna().mean()), 3),
                           "missing_typical": round(float(raw[cols].isna().mean().mean()), 3),
                           "equal_to_previous": round(float((v == prev).mean()), 3)})
        w = weather[weather.site_id == site]
        wdup = w[w.timestamp.duplicated(keep=False)].timestamp.dt.strftime("%Y-%m-%d %H:%M").unique().tolist()
        wmiss = sorted(set(grid.strftime("%Y-%m-%d %H:%M")) - set(w.timestamp.dt.strftime("%Y-%m-%d %H:%M")))
        out["per_site"][site] = {"timezone": tz[site], "meters_spring_forward_hour": spring,
                                 "weather_repeated_hours": wdup,
                                 "weather_missing_hours_n": len(wmiss),
                                 "weather_missing_spring_hours": [h for h in wmiss if h in DST_SPRING[region]],
                                 "weather_repeated_on_autumn_change": sorted(set(wdup) & set(DST_AUTUMN[region]))}
    return out


def main():
    split = C.site_split()
    meta = read_metadata()
    tz = meta.groupby("site_id").timezone.first().to_dict()
    clean = read_meters("cleaned")
    raw = read_meters("raw")
    meters = pick_meters(clean, split)
    C.MANIFESTS.mkdir(exist_ok=True)
    meters.to_csv(C.MANIFESTS / "meters.csv", index=False)

    sites = sorted(meters.site_id.unique())
    weather = read_weather(sites)
    checks = clock_checks(raw[["timestamp"] + [c for c in raw.columns[1:] if site_of(c) in sites]], weather, tz)

    # units / magnitudes and gaps of the selected meters (cleaned data = what the service sees)
    sel = clean[["timestamp"] + meters.meter_id.tolist()].set_index("timestamp")
    meta_i = meta.set_index("building_id")
    checks["units"] = "kWh per hour (BDG2 data paper: energy summed over the hour)"
    checks["selected"] = {"meters": len(meters), "sites": len(sites),
                          "by_split": meters.groupby("split").agg(meters=("meter_id", "size"), sites=("site_id", "nunique")).to_dict("index")}
    checks["gaps"] = {"missing_share": round(float(sel.isna().mean().mean()), 4),
                      "longest_gap_hours_median": int(np.median([_longest_run(sel[m].isna().values) for m in sel])),
                      "longest_gap_hours_max": int(max(_longest_run(sel[m].isna().values) for m in sel))}
    kwh_per_m2 = (sel.mean() * 8760 / meta_i.loc[sel.columns, "sqm"]).replace([np.inf], np.nan)
    checks["annual_kwh_per_m2_median"] = round(float(kwh_per_m2.median()), 1)

    tel = sel.reset_index().melt(id_vars="timestamp", var_name="meter_id", value_name="kwh").dropna()
    tel["hour"] = hour_index(tel.timestamp)
    tel["available_at"] = tel.hour + C.TELEMETRY_DELAY_H
    C.ARCHIVE.mkdir(exist_ok=True)
    tel[["meter_id", "hour", "kwh", "available_at"]].to_parquet(C.ARCHIVE / "telemetry.parquet", index=False)

    # weather: repeated wall-clock hours (autumn clock change) are averaged
    w = weather.groupby(["site_id", "timestamp"], as_index=False).airTemperature.mean()
    w = w[w.timestamp < pd.Timestamp(C.START) + pd.Timedelta(hours=C.N_HOURS)].dropna()
    w["hour"] = hour_index(w.timestamp)
    w["available_at"] = w.hour + C.WEATHER_DELAY_H
    w.rename(columns={"airTemperature": "air_temp"})[["site_id", "hour", "air_temp", "available_at"]].to_parquet(
        C.ARCHIVE / "weather.parquet", index=False)

    C.RESULTS.mkdir(exist_ok=True)
    with open(C.RESULTS / "data_checks.json", "w") as f:
        json.dump(checks, f, indent=2)
    print(json.dumps({k: v for k, v in checks.items() if k != "per_site"}, indent=2))


def _longest_run(mask):
    best = cur = 0
    for v in mask:
        cur = cur + 1 if v else 0
        best = max(best, cur)
    return best


if __name__ == "__main__":
    main()
