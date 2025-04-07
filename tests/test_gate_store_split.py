import hashlib

import numpy as np
import pandas as pd
import pytest

from dayahead import config as C
from dayahead.data import allowed_columns, date_of, day_index
from dayahead.gate import decide, window_issues
from dayahead.metrics import nmae

CFG = {"window_days": 7, "margin": 0.1, "min_points": 10}


def test_gate_prefers_baseline_only_beyond_margin():
    a = np.full(50, 10.0)
    assert decide(a + 2.0, a + 1.0, a, CFG)["use_baseline"]          # baseline half the error
    assert not decide(a + 1.0, a + 0.95, a, CFG)["use_baseline"]     # 5% better < 10% margin
    assert not decide(a + 1.0, a + 2.0, a, CFG)["use_baseline"]


def test_gate_needs_enough_points():
    a = np.full(5, 10.0)
    d = decide(a + 5, a, a, CFG)
    assert not d["use_baseline"] and d["n"] == 5


def test_gate_ignores_pairs_with_missing_values():
    a = np.full(20, 10.0)
    m = a + 2.0
    m[:15] = np.nan
    assert decide(m, a + 1.0, a, CFG)["n"] == 5


def test_gate_window_uses_only_matured_issues():
    D = day_index("2017-07-20")
    w = window_issues(D, 7)
    assert w[-1] == date_of(D - 2)          # its target day D-1 is complete by 18:00 on D
    assert len(w) == 7 and date_of(D - 1) not in w


def test_nmae():
    assert nmae([1, 3], [2, 2]) == pytest.approx(0.5)


def test_reserved_sites_are_dropped_from_any_header(tmp_path):
    p = tmp_path / "x.csv"
    p.write_text("timestamp,Keep_office_A,Drop_office_B,Keep_lab_C\n")
    assert allowed_columns(p, reserved={"Drop"}) == ["timestamp", "Keep_office_A", "Keep_lab_C"]


def test_site_split_manifest_is_the_frozen_one():
    split = C.site_split()
    groups = [set(split[k]) for k in ("reserved_project12", "test", "val", "train")]
    assert sum(map(len, groups)) == split["n_sites"] == len(set().union(*groups))
    order = sorted(set().union(*groups), key=lambda s: hashlib.sha256(f"{split['salt']}:{s}".encode()).hexdigest())
    assert set(order[:3]) == groups[0]


def test_no_reserved_site_in_meter_manifest():
    m = pd.read_csv(C.MANIFESTS / "meters.csv")
    assert not set(m.site_id) & C.reserved_sites()
    assert set(m.split) <= {"train", "val", "test"}
    split = C.site_split()
    for role in ("train", "val", "test"):
        assert set(m[m.split == role].site_id) <= set(split[role])
