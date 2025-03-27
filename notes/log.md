# log

**2025-03-12** BDG2 v1.0 from Zenodo, md5 matches. before opening any meter data: `reserve_sites.py` fixes the site split from the site names only (salted hash). reserved for project 12: Cockatoo, Crow, Peacock. test Lamb, Mouse, Swan; val Bear, Fox, Shrew.

**2025-03-14** meter files: 17,544 hours, no DST gap or repeat -> fixed clock. kWh, ~100 kWh/m2/yr median. some meters are all zeros in the *cleaned* file.

**2025-03-15** weather repeats 01:00 on the autumn change -> wall clock with DST. spring-forward hour in the meter files: missing at some sites, copied from the previous hour at others, normal at others. offsets can't be rebuilt -> fixed-clock limitation.

**2025-03-18** meter pick required 70% coverage in 2016 and 2017 -> Swan (test) lost all 19 meters: it has no 2016 data but a complete 2017. val/test sites only need 2017. 287 meters now.

**2025-03-21** first model: early stopping at iteration 1, nMAE 0.216 vs baseline 0.114. cause: 28-day mean of 0 for some meters -> infinite scaled targets.

**2025-03-22** model only when the 28-day mean is > 0: best iteration 103, nMAE 0.083 vs 0.114 (training sites, 2017 H1).

**2025-03-27** val replay + tuning: model and baseline look the same (~0.45 nMAE) and Shrew is at 0.87 - too bad to be true.
