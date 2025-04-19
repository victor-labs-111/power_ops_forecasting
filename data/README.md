# Data

**Building Data Genome 2, v1.0** - Miller et al., *The Building Data Genome Project 2, energy meter data from the ASHRAE Great Energy Predictor III competition*, Scientific Data 7, 368 (2020), doi:10.1038/s41597-020-00712-x.

| | |
| --- | --- |
| record | https://zenodo.org/records/3887306 (doi 10.5281/zenodo.3887306), published 2020-06-10 |
| file | `buds-lab/building-data-genome-project-2-v1.0.zip`, 595,266,464 bytes |
| md5 | `44393dc4cf61e84dec105e955368c890` (= Zenodo's checksum) |
| sha256 | `50ef5178c5d4ce18b0d0480140e83349d1b058f10b4b1e59b9e8698a7b8e417b` |
| source commit | buds-lab/building-data-genome-project-2 `3d0cbaf` (tag v1.0) |
| licence | record: CC BY 4.0; repository LICENSE: MIT |

Not in this repo. Unzip and put (or symlink) the extracted folder at `data/bdg2/` so that `data/bdg2/data/meters/cleaned/electricity_cleaned.csv` exists, or set `BDG2_DIR`.

Files used:

```
data/metadata/metadata.csv                   site, timezone, floor area
data/meters/cleaned/electricity_cleaned.csv  the feed and the labels
data/meters/raw/electricity.csv              only for the clock check at DST changes
data/weather/weather.csv                     observed air temperature
```

**Reserved sites** (`manifests/site_split.json`): Cockatoo, Crow, Peacock are kept for the independent evaluation in project 12. `dayahead/data.py` drops their columns before reading any csv; do not load them for anything in this project.

Units: kWh per hour. Clock: fixed local clock, 24 hours every day in the meter files (see `docs/report.md` section 2).
