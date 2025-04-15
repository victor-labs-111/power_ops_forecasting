# Runbook

## Daily run (simulated)

One issue = one call of `dayahead.service.run_issue(feeds, booster, store, issue_date, intervals, gate_cfg)`. `replay.py` calls it for every date of a period:

```
python replay.py --period test --sites train test --store store/test.sqlite
```

Each issue writes, in one transaction:

| table | key | content |
| --- | --- | --- |
| `schedules` | issue_date, meter_id, target_hour | point, lo, hi (kWh), horizon, method |
| `issue_status` | issue_date, meter_id | success / fallback / gated / failed, reason, weather_missing, scale |
| `candidates` | issue_date, meter_id, target_hour | model and baseline forecasts (the gate reads these later) |
| `runs` | run_id | as-of time, kind (live / restated), counts, alerts, gate decisions |

`target_hour` is hours since 2016-01-01 00:00 on the fixed local clock.

## Alerts and what to do

| alert / status | meaning | action |
| --- | --- | --- |
| `meter_feed_missing_today` | no reading from 00:00 to 16:00 on the issue day | check the meter feed; schedule may be fallback |
| `weather_feed_missing_today` | no weather observation on the issue day | schedule still issued (model uses NaN weather), flagged `weather_missing` |
| `negative_reading` | a negative kWh value arrived | value ignored; check the meter |
| status `fallback` | < 50% of the last 7 days arrived, or 28-day mean is 0 kWh | baseline schedule issued; reason in `issue_status` |
| status `gated` | the site's baseline beat the model over the last 7 days by > 20% | baseline schedule; reason has both nMAEs |
| status `failed` | no reading in the last 28 days | no schedule values; the failure is counted in every report |

## Reruns

* rerunning an issue with the same as-of time is safe: it replaces that issue's rows for the meters it covers and produces identical rows (`python drill.py`, scenario 1)
* after an outage is backfilled, a **restated** rerun (`run_issue(..., as_of_hour=<after backfill>, kind="restated")`) replaces the live schedule with one that uses the restored readings. Both runs stay in `runs`. Never use restated schedules to measure forecast skill: they saw data that was not available at 18:00

## Outage drill

`python drill.py` copies the test store and runs, for 2017-10-10: rerun twice, site telemetry outage + restated rerun, permanent meter loss, weather outage, negative reading, then restores the clean run and checks the schedules on the 2017 autumn clock-change days. Output: `results/drill_report.json`.

## Changing frozen settings

`manifests/site_split.json` (reserved / test / val / train sites) must not be regenerated. `configs/gate.json` and `configs/intervals.json` come from `tune_on_val.py` on the validation sites only; never tune them on test sites.
