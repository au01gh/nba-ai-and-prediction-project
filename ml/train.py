"""Train the win model: XGBoost on the 10 inputs from data/features.py.

Picks the settings with the lowest validation log loss, then scores the test season once.
Writes ml/out/model.json and ml/out/metrics.json.
Run with: python ml/train.py (after data/features.py)
"""

import json
import sys
from datetime import date
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd
from baselines import baselines
from sklearn.metrics import accuracy_score, brier_score_loss, log_loss
from xgboost import XGBClassifier

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "data"))
from features import FEATURES  # noqa: E402

GRID = {"max_depth": [2, 3, 4], "learning_rate": [0.03, 0.1]}


def scores(y, prob):
    return {
        "accuracy": float(accuracy_score(y, prob > 0.5)),
        "log_loss": float(log_loss(y, prob)),
        "brier": float(brier_score_loss(y, prob)),
    }


def calibration(y, prob):
    """When the model says 60 to 70%, does the home team win about 65% of the time?"""
    bins = pd.cut(prob, np.arange(0, 1.01, 0.1))
    table = pd.DataFrame({"y": y, "prob": prob}).groupby(bins, observed=True)
    return [
        {
            "range": str(b),
            "games": len(g),
            "said": round(float(g.prob.mean()), 3),
            "won": round(float(g.y.mean()), 3),
        }
        for b, g in table
    ]


def fit(train, valid, **settings):
    model = XGBClassifier(
        n_estimators=2000,
        early_stopping_rounds=50,  # stop adding trees when validation stops improving
        eval_metric="logloss",
        random_state=0,
        **settings,
    )
    model.fit(
        train[FEATURES], train.home_win, eval_set=[(valid[FEATURES], valid.home_win)], verbose=False
    )
    return model


if __name__ == "__main__":
    sets = {
        n: pd.read_parquet(ROOT / "data/out/features" / f"{n}.parquet")
        for n in ("train", "validation", "test")
    }
    train, valid, test = sets.values()
    tried = []
    for depth, rate in product(*GRID.values()):
        model = fit(train, valid, max_depth=depth, learning_rate=rate)
        prob = model.predict_proba(valid[FEATURES])[:, 1]
        tried.append(
            {
                "max_depth": depth,
                "learning_rate": rate,
                "trees": model.best_iteration + 1,
                **scores(valid.home_win, prob),
            }
        )
        t = tried[-1]
        print(f"depth {depth}, rate {rate}: {t['trees']} trees, log loss {t['log_loss']:.4f}")
    best = min(tried, key=lambda t: t["log_loss"])
    model = fit(train, valid, max_depth=best["max_depth"], learning_rate=best["learning_rate"])
    valid_prob = model.predict_proba(valid[FEATURES])[:, 1]
    baseline = baselines(train, valid)["better_record"]["log_loss"]
    if scores(valid.home_win, valid_prob)["log_loss"] >= baseline:
        raise SystemExit(
            "The model does not beat the better-record rule. Not scoring the test set."
        )
    # The test season is used once, here, after every choice is made.
    test_prob = model.predict_proba(test[FEATURES])[:, 1]
    metrics = {
        "trained_on": date.today().isoformat(),
        "seasons": {n: [s.season.min(), s.season.max()] for n, s in sets.items()},
        "features": FEATURES,
        "settings": {k: best[k] for k in ("max_depth", "learning_rate", "trees")},
        "grid": tried,
        "validation": scores(valid.home_win, valid_prob),
        "test": scores(test.home_win, test_prob),
        "baselines": {"validation": baselines(train, valid), "test": baselines(train, test)},
        "calibration_validation": calibration(valid.home_win, valid_prob),
        "calibration_test": calibration(test.home_win, test_prob),
    }
    out = ROOT / "ml" / "out"
    out.mkdir(exist_ok=True)
    model.save_model(out / "model.json")
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2))
    for name in ("validation", "test"):
        rows = {"model": metrics[name], **metrics["baselines"][name]}
        print(name, {k: (f"{v['accuracy']:.1%}", round(v["log_loss"], 4)) for k, v in rows.items()})
