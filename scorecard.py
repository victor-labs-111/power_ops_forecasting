"""Monitoring scorecard (markdown) from the replay outputs.

    python scorecard.py

Reads results/status_counts.csv, errors_by_site.csv, model_vs_baseline_by_site.csv,
runlog_test_train_test.jsonl and drill_report.json; writes results/scorecard.md.
"""
import json
from collections import Counter

import pandas as pd

from dayahead import config as C


def md_table(df):
    cols = list(df.columns)
    out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in df.itertuples(index=False):
        out.append("| " + " | ".join(f"{v:.3f}" if isinstance(v, float) else str(v) for v in r) + " |")
    return "\n".join(out)


def main():
    counts = pd.read_csv(C.RESULTS / "status_counts.csv")
    errs = pd.read_csv(C.RESULTS / "errors_by_site.csv")
    comp = pd.read_csv(C.RESULTS / "model_vs_baseline_by_site.csv")
    runs = [json.loads(line) for line in open(C.RESULTS / "runlog_test_train_test.jsonl")]
    drill = json.load(open(C.RESULTS / "drill_report.json"))

    alerts = Counter(a["type"] for r in runs for a in r["alerts"])
    gated = Counter(s for r in runs for s, g in r["gate"].items() if g["use_baseline"])
    worst_days = sorted(runs, key=lambda r: -(r["counts"]["fallback"] + r["counts"]["failed"]))[:5]
    tot = counts[["success", "fallback", "gated", "failed", "missing", "expected"]].sum()

    e = errs.merge(comp[["site_id", "model_nmae", "baseline_nmae"]], on="site_id")
    e["coverage_ok"] = e.coverage.between(0.75, 0.85)
    lines = [
        "# Scorecard - test replay (issues 2017-06-30 .. 2017-12-30)", "",
        f"Schedules expected {int(tot.expected)}: success {int(tot.success)}, fallback {int(tot.fallback)}, "
        f"gated {int(tot.gated)}, failed {int(tot.failed)}, missing {int(tot.missing)}.", "",
        "## Reliability by site", "", md_table(counts), "",
        "## Errors by site (kWh; coverage of the 80% interval)", "",
        md_table(e[["group", "site_id", "mae_kwh", "signed_error_kwh", "nmae", "coverage", "width_rel",
                    "model_nmae", "baseline_nmae"]]), "",
        "## Alerts over the period", "", md_table(pd.DataFrame(sorted(alerts.items()), columns=["alert", "count"])), "",
        "## Gate", "",
        md_table(pd.DataFrame(sorted(gated.items()), columns=["site", "days on baseline"])) if gated else "never triggered", "",
        "## Worst days (fallback + failed)", "",
        md_table(pd.DataFrame([{"issue": r["run_id"].split("/")[0], **r["counts"]} for r in worst_days])), "",
        "## Drill", "",
        f"- rerun of {drill['issue_date']}: duplicate keys {drill['1_rerun']['duplicate_keys']}, identical rows {drill['1_rerun']['identical_rows']}",
        f"- {drill['2_outage_and_restated_rerun']['site']} telemetry outage: live {drill['2_outage_and_restated_rerun']['live']['status']}, "
        f"restated {drill['2_outage_and_restated_rerun']['restated']['status']}",
        f"- lost meter {drill['3_lost_feed']['meter']}: {drill['3_lost_feed']['status']} ({drill['3_lost_feed']['reason']})",
        f"- {drill['4_weather_outage']['site']} weather outage: {drill['4_weather_outage']['status']}, flag {drill['4_weather_outage']['weather_missing_flag']}",
        f"- clock days 24 h schedules: {all(v['all_24_distinct_hours'] for v in drill['6_clock'].values())}", "",
    ]
    (C.RESULTS / "scorecard.md").write_text("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
