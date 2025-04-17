# Technical report: day-ahead building electricity schedules

## 1. Question and scope

Can an offline, reproducible batch job issue a full next-day hourly electricity schedule with intervals for every metered building at a fixed cutoff, keep going when telemetry is missing, and tell when a site it was not trained on would be better served by a simple baseline? Everything here is an **offline replay** of BDG2 data with simulated arrival times; nothing ran live.

## 2. Data and evidence

* Building Data Genome 2 v1.0 (Zenodo 10.5281/zenodo.3887306, published 2020-06-10, CC BY 4.0 data / MIT code), archive md5 `44393dc4cf61e84dec105e955368c890` = Zenodo's checksum. Data paper: Miller et al., Scientific Data 7, 368 (2020).
* Electricity, cleaned files (`data/meters/cleaned/electricity_cleaned.csv`), 1,578 meters at 19 sites, hourly, 2016-01-01 .. 2017-12-31. Units: kWh per hour (the paper: energy summed over the hour); median annual intensity of the selected meters 103 kWh/m2, which is plausible for non-residential electricity.
* The cleaned file still contains zero readings (some meters are zero for all 17,544 hours), although the paper describes removing zero readings for electricity. The service treats a meter whose last-28-day mean is 0 as not forecastable by the model (seasonal baseline instead).
* Gaps: 5.5% of the selected meters' hours are missing, 3.3 points of it Swan's empty 2016 (Swan has no 2016 readings at all); median longest gap 14 h.

### Site reservation

Before any meter data was explored, `reserve_sites.py` ordered the 19 site names by a salted sha256 and fixed: **reserved for project 12: Cockatoo, Crow, Peacock**; test: Lamb, Mouse, Swan; validation: Bear, Fox, Shrew; training: the other 10. The loader (`dayahead/data.py`) removes reserved columns from the csv header before reading, and a test checks that no reserved site appears in the meter manifest. The reserved sites were not used for model selection, tuning or error analysis.

### Clock

* The meter files are a complete 24-hour-per-day grid: 17,544 distinct hours, no gap at the spring change, no repeat at the autumn change.
* The weather file repeats 01:00 on the autumn change day at every site (US 2016-11-06 / 2017-11-05, UK 2016-10-30 / 2017-10-29) and lacks the spring-forward hour: it is local wall-clock time with DST.
* At the spring-forward hour the meter files differ by site: missing at Rat, Bear, Bobcat, Gator; equal to the previous hour at Panther (2016) and Lamb/Shrew (2017); mostly ordinary values at Hog and Wolf (Bull: a quarter equal to the previous hour) (`results/data_checks.json`).
* The paper says all timestamps are local time and does not mention DST.

So the real UTC offset of each meter hour cannot be reconstructed. **Fixed-clock limitation**: each site is treated as a 24-hour local clock; "18:00" and "the next day" are on that clock; the two DST days a year are 24-hour days. Repeated weather hours are averaged; weather enters only as lagged values, so a possible one-hour shift between meter and weather clocks in summer has little effect.

## 3. Issue definition

* issue: 18:00 local on day D; schedule: the 24 hours of D+1, i.e. horizons 6-29 h after the issue
* availability: a reading stamped t covers [t, t+1h) and arrives 1 h after the hour ends -> newest meter reading at the issue is 16:00; observed weather is available 1 h after the hour (newest 17:00)
* weather forecasts: none in BDG2. Using observed D+1 weather would leak; only past observations are used
* labels mature when their reading arrives; the gate only scores past target days that are complete by the issue time (issues D-W-1 .. D-2)

## 4. Method

* meters: up to 20 per site, ordered by a salted hash, with >= 70% non-missing in every year the split uses (training sites 2016 and 2017, validation/test sites 2017). The first rule required both years for every site and dropped all of Swan, which only exists in 2017
* features (`dayahead/features.py`, one builder for training and service): calendar (hour, weekday, weekend, month); same-hour lags on the issue day (only up to 16:00), 1, 6 and 13 days before the target day; mean of that hour over the last 6 days; last reading, last-24-h mean, 7-day coverage; last observed temperature, 24-h mean temperature, temperature at the same hour the day before. Load features and target are divided by the meter's last-28-day mean
* model: one LightGBM (L1 loss, 63 leaves, learning rate 0.05) for all training-site meters, fitted on 2016 issues; early stopping on 2017 H1 issues of the same sites (best iteration 103). On that period nMAE 0.083 vs 0.114 for the baseline
* seasonal baseline: same hour one week before the target day -> mean of that hour over the last 6 days -> last-28-day mean
* decision per meter: failed (no reading in 28 days) -> fallback to baseline (< 50% of the last 7 days arrived, or 28-day mean is 0) -> gated baseline -> model
* intervals: split-conformal per horizon from validation-site residuals scaled by the 28-day mean; 10% / 90% quantiles, separately for model and baseline
* gate: per site, compare stored model and baseline candidates over the last W days; use the baseline if its MAE < (1 - margin) x model MAE on >= 200 matched hours

### Validation (validation sites, issues 2016-12-31 .. 2017-06-29)

| setting | mean per-site nMAE |
| --- | --- |
| model only (no gate) | 0.1082 |
| baseline only | 0.1708 |
| gate W=7, margin 0.2 (chosen) | 0.1074 |
| best W=14 / W=28 | 0.1080 / 0.1082 |

The gate helps only marginally on the validation sites (it fired on 19 site-days, mostly at Shrew). It was frozen anyway because the requirement is to expose a baseline switch, and the test replay reports both always-model and always-baseline errors so its value can be judged.

## 5. Results (test replay)

See README for the headline table and `results/scorecard.md` for per-site detail.

* reliability: 43,792 expected schedules, 0 missing, 60 failed (Rat_education_Tristan 46, Bobcat_warehouse_Charlie 13, Gator_office_August 1 - all with no reading in the previous 28 days), 1,394 fallbacks, 906 gated
* familiar nMAE 0.081, unseen 0.073; the unseen group is not harder in this sample because Swan is very regular (0.047); Lamb (0.132) is comparable to the harder familiar sites (Bobcat 0.132, Gator 0.143, Rat 0.164)
* by horizon: error rises through the target day, from 0.066 (familiar) / 0.051 (unseen) at 00:00 to ~0.09 at 23:00
* bias is small overall (-0.25 kWh familiar, +0.42 kWh unseen) but Mouse is over-forecast by 5.4 kWh on average
* interval coverage averages 0.78 (familiar) / 0.85 (unseen, model schedules) against 0.80 nominal; per site 0.65-0.93. Zero-reading meters make the all-schedule unseen coverage look better (0.863) than it is

## 6. Verification

* rerun: the same issue run twice gives identical rows and no duplicate keys (`results/drill_report.json`, test `test_rerun_same_issue_no_duplicate_keys`)
* outage drill: removing a site's telemetry for 4 days sends its 20 meters to the baseline with the reason and an alert per meter; a meter with 30 days lost fails explicitly with no schedule values but a status row; a weather outage still issues schedules flagged `weather_missing`
* restated rerun: after the backfill arrives, a rerun with a later as-of time uses the restored readings (model instead of fallback). It is logged as `kind = restated` next to the live run. It is **not** a live prediction: it used data that did not exist at 18:00 on the issue day, so evaluation numbers come only from live runs
* clock: the schedules for 2017-10-29 (UK) and 2017-11-05 (US), both 25-hour wall-clock days, have 24 distinct hours each, as the fixed clock implies
* forecast cutoff: a test sets every reading after 16:00 on the issue day to 1e6 and checks that no feature changes; another fills the target day and checks the schedule is unchanged
* errors and coverage were recomputed independently from the store and the raw csv (outside this repo)

## 7. Limitations

Fixed clock; no weather forecasts; offline replay with idealised arrival delays; three unseen sites; marginal (not per-site) intervals; no holiday calendar; the gate's validation gain was negligible.
