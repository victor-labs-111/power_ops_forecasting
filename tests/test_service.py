import copy

import numpy as np

from dayahead import config as C
from dayahead.data import date_of
from dayahead.service import run_issue
from dayahead.store import Store

from conftest import OnesBooster

D = 45
ISSUE = date_of(D)


def statuses(store):
    return {r[0]: r[1:] for r in store.con.execute(
        "SELECT meter_id, status, method, reason, weather_missing FROM issue_status WHERE issue_date = ?", (ISSUE,))}


def test_rerun_same_issue_no_duplicate_keys(feeds, intervals, tmp_path):
    store = Store(tmp_path / "s.sqlite")
    run_issue(feeds, OnesBooster(), store, ISSUE, intervals)
    first = store.con.execute("SELECT * FROM schedules ORDER BY meter_id, target_hour").fetchall()
    run_issue(feeds, OnesBooster(), store, ISSUE, intervals)
    second = store.con.execute("SELECT * FROM schedules ORDER BY meter_id, target_hour").fetchall()
    assert store.duplicate_keys() == 0
    assert first == second
    assert len(second) == 3 * 24


def test_schedule_covers_next_day_with_horizons(feeds, intervals, tmp_path):
    store = Store(tmp_path / "s.sqlite")
    run_issue(feeds, OnesBooster(), store, ISSUE, intervals)
    rows = store.con.execute("SELECT target_hour, horizon, point, lo, hi FROM schedules WHERE meter_id = ?",
                             ("Alpha_office_M0",)).fetchall()
    th = sorted(r[0] for r in rows)
    assert th == list(range((D + 1) * 24, (D + 2) * 24))
    assert sorted(r[1] for r in rows) == list(range(24 - C.ISSUE_HOUR, 48 - C.ISSUE_HOUR))
    assert all(lo <= p <= hi for _, _, p, lo, hi in rows)


def test_missing_feed_falls_back_to_baseline(feeds, intervals, tmp_path):
    f = copy.deepcopy(feeds)
    f.Ya[0, (D - 5) * 24:(D + 1) * 24] = 10**9             # 5 days not delivered
    store = Store(tmp_path / "s.sqlite")
    run = run_issue(f, OnesBooster(), store, ISSUE, intervals)
    st = statuses(store)
    assert st["Alpha_office_M0"][0] == "fallback"
    assert st["Alpha_office_M1"][0] == "success"
    assert any(a["type"] == "meter_feed_missing_today" and a["meter"] == "Alpha_office_M0" for a in run["alerts"])
    n = store.con.execute("SELECT COUNT(*) FROM schedules WHERE meter_id = 'Alpha_office_M0'").fetchone()[0]
    assert n == 24


def test_no_data_at_all_is_an_explicit_failure(feeds, intervals, tmp_path):
    f = copy.deepcopy(feeds)
    f.Ya[1, :] = 10**9
    store = Store(tmp_path / "s.sqlite")
    run = run_issue(f, OnesBooster(), store, ISSUE, intervals)
    assert statuses(store)["Alpha_office_M1"][0] == "failed"
    assert run["counts"]["failed"] == 1
    n = store.con.execute("SELECT COUNT(*) FROM schedules WHERE meter_id = 'Alpha_office_M1'").fetchone()[0]
    assert n == 0


def test_weather_outage_still_issues_and_flags(feeds, intervals, tmp_path):
    f = copy.deepcopy(feeds)
    f.Ta[:, (D - 1) * 24:] = 10**9
    store = Store(tmp_path / "s.sqlite")
    run = run_issue(f, OnesBooster(), store, ISSUE, intervals)
    st = statuses(store)
    assert {v[0] for v in st.values()} == {"success"}
    assert {v[3] for v in st.values()} == {1}
    assert any(a["type"] == "weather_feed_missing_today" for a in run["alerts"])


def test_negative_reading_alerted_and_ignored(feeds, intervals, tmp_path):
    f = copy.deepcopy(feeds)
    f.Y[2, D * 24 + 3] = -1.0
    run = run_issue(f, OnesBooster(), Store(tmp_path / "s.sqlite"), ISSUE, intervals)
    assert [a for a in run["alerts"] if a["type"] == "negative_reading"][0]["meter"] == "Alpha_office_M2"


def test_restated_rerun_sees_backfill(feeds, intervals, tmp_path):
    f = copy.deepcopy(feeds)
    f.Ya[0, (D - 5) * 24:(D + 1) * 24] = (D + 1) * 24 + 9   # arrives the next morning
    store = Store(tmp_path / "s.sqlite")
    run_issue(f, OnesBooster(), store, ISSUE, intervals)
    assert statuses(store)["Alpha_office_M0"][0] == "fallback"
    run_issue(f, OnesBooster(), store, ISSUE, intervals, as_of_hour=(D + 1) * 24 + 9, kind="restated")
    assert statuses(store)["Alpha_office_M0"][0] == "success"
    kinds = [r[0] for r in store.con.execute("SELECT kind FROM runs ORDER BY kind")]
    assert kinds == ["live", "restated"]
    assert store.duplicate_keys() == 0


def test_target_day_is_never_read(feeds, intervals, tmp_path):
    f = copy.deepcopy(feeds)
    s1 = Store(tmp_path / "a.sqlite")
    run_issue(f, OnesBooster(), s1, ISSUE, intervals)
    f.Y[:, (D + 1) * 24:] = 1e6
    f.Ya[:, (D + 1) * 24:] = 0                              # even if it were "available"
    s2 = Store(tmp_path / "b.sqlite")
    run_issue(f, OnesBooster(), s2, ISSUE, intervals)
    q = "SELECT point FROM schedules ORDER BY meter_id, target_hour"
    assert s1.con.execute(q).fetchall() == s2.con.execute(q).fetchall()
