"""Fit the pooled model on the training sites.

    python train.py

fit: training sites, issues in the train period (2016)
early stopping: training sites, issues in the val period (2017 H1)
Validation and test sites are not used here. Writes models/lgbm.txt and
results/train_report.json.
"""
import json
import time

import lightgbm as lgb
import numpy as np

from dayahead import config as C
from dayahead.arrays import Feeds
from dayahead.data import day_index, load_archive
from dayahead.features import FEATURES, build
from dayahead.metrics import nmae
from dayahead.model import PARAMS, predict, rows


def period_days(name):
    a, b = C.PERIODS[name]
    return np.arange(day_index(a), day_index(b) + 1)


def main():
    tel, wx, meters = load_archive()
    feeds = Feeds(tel, wx, meters[meters.split == "train"])
    Y, T, ms = feeds.as_of(np.iinfo(np.int32).max)       # history is complete for training
    f_fit = build(Y, T, ms, period_days("train"))
    f_val = build(Y, T, ms, period_days("val"))
    Xf, yf, _ = rows(f_fit)
    Xv, yv, _ = rows(f_val)
    print("rows", Xf.shape, Xv.shape)
    t0 = time.time()
    booster = lgb.train(PARAMS, lgb.Dataset(Xf, yf, feature_name=FEATURES), num_boost_round=3000,
                        valid_sets=[lgb.Dataset(Xv, yv, feature_name=FEATURES)],
                        callbacks=[lgb.early_stopping(100, verbose=False), lgb.log_evaluation(200)])
    C.MODELS.mkdir(exist_ok=True)
    booster.save_model(str(C.MODELS / "lgbm.txt"), num_iteration=booster.best_iteration)

    pv = predict(booster, f_val)
    tg = f_val["target"]
    both = ~np.isnan(pv) & ~np.isnan(tg)
    report = {
        "rows_fit": int(len(yf)), "rows_early_stopping": int(len(yv)), "best_iteration": booster.best_iteration,
        "seconds": round(time.time() - t0),
        "train_sites_val_period_nmae": {"model": nmae(pv[both], tg[both]), "baseline": nmae(f_val["baseline"][both], tg[both])},
        "feature_importance_gain": dict(sorted(zip(FEATURES, booster.feature_importance("gain").round(1).tolist()),
                                               key=lambda kv: -kv[1])),
    }
    with open(C.RESULTS / "train_report.json", "w") as f:
        json.dump(report, f, indent=2)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
