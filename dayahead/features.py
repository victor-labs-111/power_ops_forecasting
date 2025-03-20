"""Causal features for a day-ahead schedule, shared by training and the
service.

For an issue at 18:00 on day D (target day D+1, hours 0-23) only meter
readings stamped <= D 16:00 and weather <= D 17:00 may be used. The arrays
passed in can also hide readings that have not arrived (outages): the
builder only ever reads hours <= that cutoff, and NaN means "not available".

Everything is scaled by the meter's own mean of the last 28 days, so one
model can be pooled across buildings of very different size.
"""
import warnings

import numpy as np
import pandas as pd

from . import config as C

FEATURES = ["hour", "dow", "weekend", "month",
            "lag_d0", "lag_d1", "lag_d6", "lag_d13", "mean7", "last_obs", "mean_last24", "cov7",
            "temp_last", "temp_mean24", "temp_d1_same_hour"]

LAST_METER_HOUR = C.ISSUE_HOUR - C.TELEMETRY_DELAY_H      # 16
LAST_WEATHER_HOUR = C.ISSUE_HOUR - C.WEATHER_DELAY_H      # 17
HISTORY_DAYS = 29                                         # oldest hour the builder touches: (D-28)*24


def _window_mean(cs, cnt, end, length):
    """Mean of the `length` hours ending at index `end` (inclusive), from
    cumulative sums along the last axis."""
    s = cs[..., end] - cs[..., end - length]
    n = cnt[..., end] - cnt[..., end - length]
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(n > 0, s / n, np.nan), n


def build(Y, T, meter_site, days, offset=0):
    """Y: (M, H) kWh, NaN = missing / not yet arrived; T: (S, H) air temperature;
    meter_site: (M,) row of T for each meter; days: (n,) issue day indices;
    offset: absolute hour of column 0 of Y and T.

    Returns dict with X (n, M, 24, F), scale (n, M), cov7 (n, M),
    baseline (n, M, 24) in kWh, and target (n, M, 24) in kWh (NaN if the
    target hours are outside the arrays)."""
    days = np.asarray(days)
    M, H = Y.shape
    h = np.arange(24)
    rel = lambda a: a - offset
    # cumulative sums with a leading zero column so window ends can be indexed directly
    Yz = np.nan_to_num(Y)
    cs = np.concatenate([np.zeros((M, 1)), np.cumsum(Yz, 1, dtype=np.float64)], 1)
    cnt = np.concatenate([np.zeros((M, 1)), np.cumsum(~np.isnan(Y), 1)], 1)
    c = rel(days * 24 + LAST_METER_HOUR) + 1            # +1: cumulative arrays are shifted by one

    scale, _ = _window_mean(cs, cnt, c, 28 * 24)                   # (M, n)
    mean24, _ = _window_mean(cs, cnt, c, 24)
    _, n7 = _window_mean(cs, cnt, c, 7 * 24)
    cov7 = n7 / (7 * 24)

    def at(day_shift, hours=h):
        idx = rel((days + day_shift)[:, None] * 24 + hours)        # (n, 24)
        ok = (idx >= 0) & (idx < H)
        v = Y[:, np.clip(idx, 0, H - 1)]                           # (M, n, 24)
        return np.where(ok[None], v, np.nan)

    lag_d0 = np.where((h <= LAST_METER_HOUR)[None, None], at(0), np.nan)   # same hour on the issue day
    lag_d1, lag_d6, lag_d13 = at(-1), at(-6), at(-13)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)     # all-NaN slices -> NaN is what we want
        mean7 = np.nanmean(np.stack([at(-k) for k in range(1, 7)]), 0)
    last_obs = Y[:, rel(days * 24 + LAST_METER_HOUR)]

    Ts = T[meter_site]                                                      # (M, H)
    tl = rel(days * 24 + LAST_WEATHER_HOUR)
    temp_last = Ts[:, tl]
    Tcs = np.concatenate([np.zeros((M, 1)), np.cumsum(np.nan_to_num(Ts), 1)], 1)
    Tcnt = np.concatenate([np.zeros((M, 1)), np.cumsum(~np.isnan(Ts), 1)], 1)
    temp_mean24, _ = _window_mean(Tcs, Tcnt, tl + 1, 24)
    idx = rel((days - 1)[:, None] * 24 + h)
    temp_d1 = Ts[:, idx]

    sc = scale[..., None]
    dates = pd.Timestamp(C.START) + pd.to_timedelta(days + 1, "D")
    dow = dates.dayofweek.values[:, None]
    cal = np.stack(np.broadcast_arrays(h[None, :], dow, dow >= 5, dates.month.values[:, None]), -1)
    cal = np.broadcast_to(cal[None].astype(np.float32), (M, len(days), 24, 4))
    with np.errstate(invalid="ignore", divide="ignore"):
        norm = lambda a: a / sc
        cols = [norm(lag_d0), norm(lag_d1), norm(lag_d6), norm(lag_d13), norm(mean7),
                np.repeat((last_obs / scale)[..., None], 24, -1), np.repeat((mean24 / scale)[..., None], 24, -1),
                np.repeat(cov7[..., None], 24, -1),
                np.repeat(temp_last[..., None], 24, -1), np.repeat(temp_mean24[..., None], 24, -1), temp_d1]
    X = np.concatenate([cal, np.stack(cols, -1).astype(np.float32)], -1)    # (M, n, 24, F)

    # seasonal baseline: same hour a week before the target day, else the
    # mean of that hour over the last 6 days, else the 28-day mean
    base = np.where(np.isnan(lag_d6), mean7, lag_d6)
    base = np.where(np.isnan(base), sc, base)

    target = at(1)
    tr = lambda a: np.moveaxis(a, 0, 1)
    return {"X": tr(X), "scale": scale.T, "cov7": cov7.T, "baseline": tr(base), "target": tr(target)}
