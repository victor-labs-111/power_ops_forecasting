# Scorecard - test replay (issues 2017-06-30 .. 2017-12-30)

Schedules expected 43792: success 41432, fallback 1394, gated 906, failed 60, missing 0.

## Reliability by site

| group | site_id | success | fallback | gated | failed | missing | expected |
|---|---|---|---|---|---|---|---|
| familiar | Bobcat | 3500 | 167 | 0 | 13 | 0 | 3680 |
| familiar | Bull | 3675 | 5 | 0 | 0 | 0 | 3680 |
| familiar | Eagle | 3639 | 41 | 0 | 0 | 0 | 3680 |
| familiar | Gator | 3393 | 228 | 58 | 1 | 0 | 3680 |
| familiar | Hog | 3675 | 5 | 0 | 0 | 0 | 3680 |
| familiar | Moose | 1988 | 30 | 190 | 0 | 0 | 2208 |
| familiar | Panther | 3674 | 6 | 0 | 0 | 0 | 3680 |
| familiar | Rat | 3582 | 52 | 0 | 46 | 0 | 3680 |
| familiar | Robin | 3680 | 0 | 0 | 0 | 0 | 3680 |
| familiar | Wolf | 3660 | 0 | 20 | 0 | 0 | 3680 |
| unseen | Lamb | 2825 | 292 | 563 | 0 | 0 | 3680 |
| unseen | Mouse | 645 | 568 | 75 | 0 | 0 | 1288 |
| unseen | Swan | 3496 | 0 | 0 | 0 | 0 | 3496 |

## Errors by site (kWh; coverage of the 80% interval)

| group | site_id | mae_kwh | signed_error_kwh | nmae | coverage | width_rel | model_nmae | baseline_nmae |
|---|---|---|---|---|---|---|---|---|
| familiar | Bobcat | 9.770 | -0.522 | 0.132 | 0.748 | 0.306 | 0.132 | 0.165 |
| familiar | Bull | 9.644 | 0.688 | 0.051 | 0.858 | 0.308 | 0.050 | 0.072 |
| familiar | Eagle | 13.513 | -1.097 | 0.073 | 0.812 | 0.308 | 0.072 | 0.099 |
| familiar | Gator | 10.151 | 1.242 | 0.143 | 0.672 | 0.311 | 0.142 | 0.218 |
| familiar | Hog | 31.324 | 1.206 | 0.098 | 0.772 | 0.314 | 0.098 | 0.141 |
| familiar | Moose | 32.219 | -4.064 | 0.049 | 0.934 | 0.310 | 0.047 | 0.057 |
| familiar | Panther | 7.650 | -0.384 | 0.077 | 0.853 | 0.308 | 0.077 | 0.115 |
| familiar | Rat | 13.438 | -0.934 | 0.164 | 0.682 | 0.311 | 0.163 | 0.235 |
| familiar | Robin | 10.836 | 0.390 | 0.055 | 0.874 | 0.309 | 0.055 | 0.080 |
| familiar | Wolf | 13.716 | -0.509 | 0.146 | 0.649 | 0.310 | 0.146 | 0.196 |
| unseen | Lamb | 2.773 | -0.846 | 0.132 | 0.826 | 0.281 | 0.134 | 0.172 |
| unseen | Mouse | 16.668 | 5.387 | 0.105 | 0.897 | 0.340 | 0.108 | 0.158 |
| unseen | Swan | 5.786 | -0.038 | 0.047 | 0.890 | 0.309 | 0.047 | 0.066 |

## Alerts over the period

| alert | count |
|---|---|
| meter_feed_missing_today | 371 |
| weather_feed_missing_today | 9 |

## Gate

| site | days on baseline |
|---|---|
| Gator | 3 |
| Lamb | 30 |
| Moose | 16 |
| Mouse | 22 |
| Wolf | 1 |

## Worst days (fallback + failed)

| issue | success | fallback | gated | failed |
|---|---|---|---|---|
| 2017-12-03 | 212 | 13 | 12 | 1 |
| 2017-12-04 | 212 | 13 | 12 | 1 |
| 2017-12-05 | 224 | 13 | 0 | 1 |
| 2017-12-10 | 224 | 13 | 0 | 1 |
| 2017-12-11 | 224 | 13 | 0 | 1 |

## Drill

- rerun of 2017-10-10: duplicate keys 0, identical rows True
- Hog telemetry outage: live ['fallback'], restated ['success']
- lost meter Panther_assembly_Pamella: failed (no readings in the last 28 days)
- Lamb weather outage: ['fallback', 'success'], flag [1]
- clock days 24 h schedules: True
