import numpy as np


def nmae(pred, actual):
    """sum |error| / sum actual (scale-free MAE)."""
    pred, actual = np.asarray(pred, float), np.asarray(actual, float)
    return float(np.abs(pred - actual).sum() / actual.sum())
