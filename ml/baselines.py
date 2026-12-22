"""Two simple rules the model has to beat, scored on the validation season.

Run with: python ml/baselines.py (after data/features.py, which writes the train and valid sets)
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).parent.parent
RULES = {
    "always_home": lambda df: np.ones(len(df), dtype=int),
    # Equal records go to the home team.
    "better_record": lambda df: (df.home_win_pct >= df.away_win_pct).astype(int).to_numpy(),
}


def score(home_win, prob):
    """Accuracy and log loss. Log loss is how far off the chances were: 0.693 is a coin flip."""
    right = np.where(home_win == 1, prob, 1 - prob)
    return {"accuracy": float((right > 0.5).mean()), "log_loss": float(-np.log(right).mean())}


def baselines(train, valid):
    scores = {}
    for name, rule in RULES.items():
        # A rule only picks a side, so its chance is how often the home team won in training
        # when the rule made the same pick.
        chance = train.home_win.groupby(rule(train)).mean()
        assert chance.get(1) > 0.5 and chance.get(0, 0) < 0.5  # so the chance agrees with the pick
        prob = chance.reindex(rule(valid)).to_numpy()
        scores[name] = score(valid.home_win.to_numpy(), prob)
    return scores


if __name__ == "__main__":
    sets = ROOT / "data" / "out" / "features"
    scores = baselines(
        *(pd.read_parquet(sets / f"{name}.parquet") for name in ("train", "validation"))
    )
    out = ROOT / "ml" / "out" / "metrics_baselines.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(scores, indent=2))
    for name, s in scores.items():
        print(f"{name}: accuracy {s['accuracy']:.1%}, log loss {s['log_loss']:.4f}")
