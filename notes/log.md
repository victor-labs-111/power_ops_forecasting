# log

**2025-03-12** BDG2 v1.0 from Zenodo, md5 matches. before opening any meter data: `reserve_sites.py` fixes the site split from the site names only (salted hash). reserved for project 12: Cockatoo, Crow, Peacock. test Lamb, Mouse, Swan; val Bear, Fox, Shrew.

**2025-03-14** meter files: 17,544 hours, no DST gap or repeat -> fixed clock. kWh, ~100 kWh/m2/yr median. some meters are all zeros in the *cleaned* file.

**2025-03-15** weather repeats 01:00 on the autumn change -> wall clock with DST. spring-forward hour in the meter files: missing at some sites, copied from the previous hour at others, normal at others. offsets can't be rebuilt -> fixed-clock limitation.

**2025-03-18** meter pick required 70% coverage in 2016 and 2017 -> Swan (test) lost all 19 meters: it has no 2016 data but a complete 2017. val/test sites only need 2017. 287 meters now.

**2025-03-21** first model: early stopping at iteration 1, nMAE 0.216 vs baseline 0.114. cause: 28-day mean of 0 for some meters -> infinite scaled targets.

**2025-03-22** model only when the 28-day mean is > 0: best iteration 103, nMAE 0.083 vs 0.114 (training sites, 2017 H1).

**2025-03-27** val replay + tuning: model and baseline look the same (~0.45 nMAE) and Shrew is at 0.87 - too bad to be true.

**2025-03-29** found it: candidates were stored with target_hour = 0..23 instead of the absolute hour, so the gate and the tuning matched forecasts with readings from 1 Jan 2016. after the fix: model 0.108, baseline 0.171, gate (W 7, margin 0.2) 0.107 on the validation sites. gate hardly matters there. FROZEN: intervals + gate.

**2025-04-01** test replay: 43,792 schedules, 60 failed, 0 missing, 0 duplicate keys. nMAE familiar 0.081, unseen 0.073. model beats the baseline at every site.

**2025-04-03** drill: rerun identical; Hog outage -> fallback, restated rerun after backfill -> model; lost meter -> failed; weather outage -> flagged; clock days have 24 h.

**2025-04-08** fallback reasons were wrong: 1,213 of 1,394 fallbacks are meters with a 0 kWh 28-day mean, not missing data. reason fixed. these zero meters are "covered" trivially ([0, 0]) -> report coverage for model schedules separately (unseen 0.848 instead of 0.863).
