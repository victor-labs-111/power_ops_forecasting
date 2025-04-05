"""Synthetic feeds so the service can be tested without BDG2."""
import numpy as np
import pandas as pd
import pytest

from dayahead import config as C
from dayahead.arrays import Feeds

N_DAYS = 70


class OnesBooster:
    """Stands in for LightGBM: predicts a scaled load of 1.0."""

    def predict(self, X, num_threads=None):
        return np.ones(len(X))


def synthetic_tables(n_meters=3):
    hours = np.arange(N_DAYS * 24)
    rows = []
    for k in range(n_meters):
        load = 10 * (k + 1) * (1.2 + np.sin(2 * np.pi * (hours % 24) / 24))
        rows.append(pd.DataFrame({"meter_id": f"Alpha_office_M{k}", "hour": hours, "kwh": load.astype(np.float32),
                                  "available_at": hours + C.TELEMETRY_DELAY_H}))
    tel = pd.concat(rows, ignore_index=True)
    wx = pd.DataFrame({"site_id": "Alpha", "hour": hours, "air_temp": 15.0, "available_at": hours + C.WEATHER_DELAY_H})
    meters = pd.DataFrame({"meter_id": [f"Alpha_office_M{k}" for k in range(n_meters)], "site_id": "Alpha"})
    return tel, wx, meters


@pytest.fixture
def feeds():
    tel, wx, meters = synthetic_tables()
    return Feeds(tel, wx, meters)


@pytest.fixture
def intervals():
    return {"model": {"lo": [-0.1] * 24, "hi": [0.1] * 24}, "baseline": {"lo": [-0.2] * 24, "hi": [0.2] * 24}}
