"""two simple rules the model has to beat

run from the repo root with: python ml/baselines.py
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).parent.parent
RULES = {
    "always_home": lambda df: np.ones(len(df), dtype = int),
    # equal records go to the home team
    "better_record": lambda df: (df.home_win_pct >= df.away_win_pct).astype(int).to_numpy(),
}


def score(home_win, prob):
    """accuracy and log loss, where 0.693 is a coin flip"""
    right = np.where(home_win == 1, prob, 1 - prob)
    return {"accuracy": float((right > 0.5).mean()), "log_loss": float(-np.log(right).mean())}


def baselines(train, validation):
    scores = {}
    for name, rule in RULES.items():
        # how often the home team won in training when the rule made the same pick
        chance = train.home_win.groupby(rule(train)).mean()
        assert chance.get(1) > 0.5 and chance.get(0, 0) < 0.5  # so the chance agrees with the pick
        prob = chance.reindex(rule(validation)).to_numpy()
        scores[name] = score(validation.home_win.to_numpy(), prob)
    return scores


if __name__ == "__main__":
    sets = ROOT / "data" / "out" / "features"
    scores = baselines(
        *(pd.read_parquet(sets / f"{name}.parquet") for name in ("train", "validation"))
    )
    out = ROOT / "ml" / "out" / "metrics_baselines.json"
    out.parent.mkdir(exist_ok = True)
    out.write_text(json.dumps(scores, indent = 2))
    for name, s in scores.items():
        print(f"{name}: accuracy {s['accuracy']:.1%}, log loss {s['log_loss']:.4f}")
