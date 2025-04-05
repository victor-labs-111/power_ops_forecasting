import numpy as np

from dayahead.features import FEATURES, LAST_METER_HOUR, build


def test_forecast_cutoff_nothing_after_16h_is_used(feeds):
    D = 40
    Y, T, ms = feeds.as_of(10**9)
    a = build(Y, T, ms, np.array([D]))
    Y2, T2 = Y.copy(), T.copy()
    Y2[:, D * 24 + LAST_METER_HOUR + 1:] = 1e6          # anything after the cutoff
    T2[:, D * 24 + 18:] = 99.0                            # weather after 17:00
    b = build(Y2, T2, ms, np.array([D]))
    np.testing.assert_array_equal(np.nan_to_num(a["X"], nan=-1), np.nan_to_num(b["X"], nan=-1))
    np.testing.assert_array_equal(a["baseline"], b["baseline"])
    assert not np.array_equal(np.nan_to_num(a["target"]), np.nan_to_num(b["target"]))   # the target does see it


def test_same_day_lag_only_up_to_cutoff(feeds):
    Y, T, ms = feeds.as_of(10**9)
    X = build(Y, T, ms, np.array([40]))["X"]
    lag_d0 = X[..., FEATURES.index("lag_d0")]
    assert np.isnan(lag_d0[..., LAST_METER_HOUR + 1:]).all()
    assert not np.isnan(lag_d0[..., :LAST_METER_HOUR + 1]).any()


def test_offset_window_gives_same_features(feeds):
    D, off = 40, (40 - 29) * 24
    Y, T, ms = feeds.as_of(10**9)
    full = build(Y, T, ms, np.array([D]))
    Yw, Tw, _ = feeds.as_of(10**9, off, (D + 2) * 24)
    win = build(Yw, Tw, ms, np.array([D]), offset=off)
    np.testing.assert_allclose(np.nan_to_num(full["X"]), np.nan_to_num(win["X"]), rtol=1e-6)
    np.testing.assert_allclose(full["scale"], win["scale"], rtol=1e-6)


def test_baseline_falls_back_through_the_chain(feeds):
    D = 40
    Y, T, ms = feeds.as_of(10**9)
    Y[0, (D - 6) * 24:(D - 5) * 24] = np.nan              # last week's target day missing
    f = build(Y, T, ms, np.array([D]))
    mean_of_week = np.nanmean(np.stack([Y[0, (D - k) * 24:(D - k + 1) * 24] for k in range(1, 7)]), 0)
    np.testing.assert_allclose(f["baseline"][0, 0], mean_of_week, rtol=1e-5)
    Y[0, (D - 6) * 24:(D + 1) * 24] = np.nan              # whole last week missing -> 28-day mean
    f = build(Y, T, ms, np.array([D]))
    assert np.allclose(f["baseline"][0, 0], f["scale"][0, 0])


def test_scale_is_28_day_mean_of_visible_hours(feeds):
    D = 40
    Y, T, ms = feeds.as_of(10**9)
    f = build(Y, T, ms, np.array([D]))
    end = D * 24 + LAST_METER_HOUR
    np.testing.assert_allclose(f["scale"][0], Y[:, end - 28 * 24 + 1:end + 1].mean(1), rtol=1e-5)
