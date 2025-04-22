# dayahead-ops: day-ahead building electricity schedules (offline simulation)

A batch service that, every day at **18:00 local**, issues an hourly electricity schedule with 80% intervals for **all 24 hours of the next day** for each metered building, using only data that had arrived by then. It is replayed offline over 2017 on Building Data Genome 2 (BDG2) meters. It handles missing telemetry (fallback / explicit failure), reruns idempotently, and can switch an unseen site to a seasonal baseline when the baseline has been doing better there.

Engineering capstone; technical report in [`docs/report.md`](docs/report.md), operating instructions in [`docs/runbook.md`](docs/runbook.md), monitoring scorecard in [`results/scorecard.md`](results/scorecard.md).

## Results (test replay, issues 2017-06-30 .. 2017-12-30)

238 meters, 184 issues -> **43,792 expected schedules**: 41,432 model, 906 gated to the baseline, 1,394 fallback to the baseline (1,213 because the meter read 0 kWh for 28 days, 181 because less than half of the last week arrived), **60 failed** (no reading in 28 days; 3 meters), **0 missing**. Rerunning an issue never created duplicate keys.

| | familiar sites (10, in training) | unseen sites (Lamb, Mouse, Swan) |
| --- | --- | --- |
| scored hours | 831,754 | 201,926 |
| MAE | 14.5 kWh | 6.1 kWh |
| nMAE (sum abs error / sum load) | **0.081** | **0.073** |
| signed error (forecast - actual) | -0.25 kWh | +0.42 kWh |
| 80% interval coverage, all schedules | 0.780 | 0.863 |
| 80% interval coverage, model schedules only | 0.778 | 0.848 |
| interval width / load | 0.31 | 0.31 |
| always-model / always-baseline nMAE, hours where the model was eligible | 0.081 / 0.112 | 0.074 / 0.104 (baseline: Lamb 0.172, Mouse 0.158, Swan 0.066) |

* the pooled model beats the seasonal baseline at **every** site (`results/model_vs_baseline_by_site.csv`); no unseen site is better served by the baseline overall. The gate, frozen on the validation sites, still moved Lamb (30 days), Mouse (22) and Moose (16) to the baseline at times; on Lamb and Mouse the served forecast was slightly better than always using the model (0.132 vs 0.134, 0.105 vs 0.108)
* error grows with horizon: nMAE 0.066 at 6 h ahead (00:00) to 0.094 at 29 h (23:00) on familiar sites; 0.051 to 0.092 on unseen sites (`results/errors_by_horizon.png`)
* intervals calibrated on the validation sites are about right on average but not per site: coverage 0.65 (Wolf) to 0.93 (Moose)
* the all-schedule coverage of unseen sites is flattered by meters that read 0 kWh: forecast 0, interval [0, 0], always "covered"

Per site and horizon: `results/errors_by_site.csv`, `results/errors_by_site_horizon.csv`, `results/errors_by_horizon.csv`; reliability: `results/status_counts.csv`.

## Design in one screen

* **clock**: BDG2 timestamps are local time on a **fixed 24-hour clock** (the meter files never skip or repeat an hour; the weather file does repeat 01:00 at the autumn change). Sites handle the spring-forward hour differently (missing / repeated / normal value), so UTC offsets can't be rebuilt -> fixed-clock limitation, see report.
* **availability**: a reading stamped t covers [t, t+1h) and arrives 1 h later -> at 18:00 the newest reading is 16:00. Observed weather up to 17:00. No weather forecasts exist in BDG2, so tomorrow's weather is not used.
* **sites** (`manifests/site_split.json`, written by `reserve_sites.py` from site names only, before any exploration): 3 reserved for project 12 (never loaded), 3 test, 3 validation, 10 training. 287 meters picked by hash with >= 70% coverage in the years their split uses (`manifests/meters.csv`).
* **model**: pooled LightGBM (L1) on targets scaled by each meter's last-28-day mean; features are same-hour lags (issue day if <= 16:00, 1, 6 and 13 days before the target day), 6-day mean, recent level, coverage, last observed temperature, calendar. Seasonal baseline: same hour a week earlier -> 6-day mean -> 28-day mean.
* **intervals**: split-conformal per horizon on the validation sites (separately for model and baseline).
* **gate**: per site, look back 7 days at stored model / baseline candidates; use the baseline if it beat the model by > 20% on >= 200 matched hours. Frozen on validation sites (`configs/gate.json`, `results/gate_tuning.csv`).
* **batch**: `dayahead/service.py` - as-of feed snapshot -> schema checks / alerts -> features -> model / gated / fallback / failed -> SQLite store; one transaction per issue replaces earlier rows, so reruns are idempotent; restated reruns are logged as such.

## Running

```
python -m venv .venv && . .venv/bin/activate          # python 3.12.9
pip install -r requirements.txt
# BDG2 v1.0 in data/bdg2 (see data/README.md)
python reserve_sites.py          # only if manifests/site_split.json is missing - never re-draw it
python prepare_data.py           # meter pick, checks, feed archives
python train.py                  # training sites, 2016 (early stopping on 2017 H1)
python replay.py --period val --sites val --store store/val.sqlite --no-gate --no-intervals
python tune_on_val.py            # intervals + gate from validation sites
python replay.py --period test --sites train test --store store/test.sqlite
python evaluate.py
python drill.py                  # rerun / outage / failure / weather / clock checks
python scorecard.py
pytest
```

Full pipeline ~2 minutes on 2 CPU cores (replay of the test period: ~25 s).

## Limitations

* offline replay of 2017 with simulated arrival times, not a live system
* fixed clock: DST transitions are not represented (a 23/25-hour wall-clock day is a 24-hour day here)
* no weather forecasts; weather enters only as past observations
* three unseen test sites, two of them small (Mouse 7 meters) or with many zero-reading meters
* intervals are marginal (per horizon), not per site; coverage varies 0.65-0.93 across sites
* no holiday calendar
