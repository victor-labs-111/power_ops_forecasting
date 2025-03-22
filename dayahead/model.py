"""Pooled LightGBM on scaled targets, and the eligibility rules."""
import lightgbm as lgb
import numpy as np

from . import config as C
from .features import FEATURES

PARAMS = {"objective": "l1", "learning_rate": 0.05, "num_leaves": 63, "min_data_in_leaf": 200,
          "feature_fraction": 0.9, "bagging_fraction": 0.8, "bagging_freq": 1, "seed": 0,
          "num_threads": 2, "verbose": -1, "deterministic": True, "force_row_wise": True}


def eligible(f):
    """(n, M) mask: the model may be used (recent data good enough and a
    positive 28-day scale - a meter reading 0 for four weeks would give
    infinite scaled targets)."""
    with np.errstate(invalid="ignore"):
        return (f["scale"] > 0) & (f["cov7"] >= C.MIN_RECENT_COVERAGE)


def rows(f, need_target=True):
    """Flatten features of eligible (issue, meter) pairs to a 2-D table."""
    ok = eligible(f)[..., None] & np.ones(24, bool)
    if need_target:
        ok &= ~np.isnan(f["target"])
    X = f["X"][ok]
    y = (f["target"] / f["scale"][..., None])[ok] if need_target else None
    return X, y, ok


def predict(booster, f):
    """kWh predictions (n, M, 24); NaN where the model is not eligible."""
    out = np.full(f["baseline"].shape, np.nan)
    ok = eligible(f)
    if ok.any():
        X = f["X"][ok].reshape(-1, len(FEATURES))
        p = booster.predict(X, num_threads=PARAMS["num_threads"]).reshape(-1, 24)
        out[ok] = np.clip(p, 0, None) * f["scale"][ok][:, None]
    return out


def load(path=None):
    return lgb.Booster(model_file=str(path or C.MODELS / "lgbm.txt"))
