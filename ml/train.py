"""Train the win model: XGBoost on the 10 inputs from data/features.py.

Picks the settings with the lowest validation log loss, then scores the test season once and
compares it with the model the API uses now. Then refits the same settings on every game.
Writes ml/out/model.json and ml/out/metrics.json. Steps: ml/RETRAIN.md.
Run with: python ml/train.py (after data/features.py). Add --upload to push the new model to
Hugging Face when it is no worse than the current one (needs HF_TOKEN).
"""

import json
import os
import re
import sys
from datetime import date
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd
import xgboost as xgb
from baselines import baselines
from dotenv import load_dotenv
from huggingface_hub import HfApi, hf_hub_download
from sklearn.metrics import accuracy_score, brier_score_loss, log_loss
from xgboost import XGBClassifier

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "data"))
from features import FEATURES  # noqa: E402

REPO = "au01hf/nba-ai-and-prediction-project"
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


def current_model(test):
    """The model the API uses now, scored on test games it was not trained on."""
    # The API pins the version in code; read it there so the two cannot disagree.
    revision = re.search(r'REVISION = "(\w+)"', (ROOT / "api/tools/predict.py").read_text())[1]

    def get(name):
        return hf_hub_download(REPO, name, revision=revision, token=os.environ["HF_TOKEN"])

    booster = xgb.Booster()
    booster.load_model(get("model.json"))
    # A refit model has seen test games up to its "through" date, so only newer games count.
    since = json.loads(Path(get("metrics.json")).read_text()).get("refit", {}).get("through")
    games = test[test.game_date.astype(str) > since] if since else test
    trees = (0, int(booster.attr("best_iteration")) + 1)
    prob = booster.predict(xgb.DMatrix(games[FEATURES]), iteration_range=trees)
    return {"revision": revision, "games": len(games), "since": since, "prob": prob, "rows": games}


if __name__ == "__main__":
    sets = {
        n: pd.read_parquet(ROOT / "data/out/features" / f"{n}.parquet")
        for n in ("train", "validation", "test")
    }
    load_dotenv()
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
    current = current_model(test)
    same_games = current["rows"]
    new_loss = log_loss(same_games.home_win, model.predict_proba(same_games[FEATURES])[:, 1])
    current_loss = log_loss(same_games.home_win, current["prob"])
    # Refit on every finished game with the chosen settings, so the newest games count too.
    everything = pd.concat([train, valid, test])
    final = XGBClassifier(
        n_estimators=model.best_iteration + 1,
        eval_metric="logloss",
        random_state=0,
        max_depth=best["max_depth"],
        learning_rate=best["learning_rate"],
    )
    final.fit(everything[FEATURES], everything.home_win)
    final.get_booster().set_attr(best_iteration=str(model.best_iteration))  # the API reads this
    final_prob = final.predict_proba(test[FEATURES])[:, 1]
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
        "test_games": {"count": len(test), "through": str(test.game_date.max())},
        "against_current": {
            "revision": current["revision"],
            "games": current["games"],
            "after": current["since"],
            "new_log_loss": float(new_loss),
            "current_log_loss": float(current_loss),
        },
        # Its test score is not honest (it trained on those games); test_predict.py uses it to
        # check that the API rebuilds the same inputs.
        "refit": {
            "games": len(everything),
            "through": str(everything.game_date.max()),
            "test_log_loss": float(
                log_loss(test.home_win, final.predict_proba(test[FEATURES])[:, 1])
            ),
        },
    }
    out = ROOT / "ml" / "out"
    out.mkdir(exist_ok=True)
    final.save_model(out / "model.json")
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2))
    for name in ("validation", "test"):
        rows = {"model": metrics[name], **metrics["baselines"][name]}
        print(name, {k: (f"{v['accuracy']:.1%}", round(v["log_loss"], 4)) for k, v in rows.items()})
    print(
        f"on {current['games']} test games: new {new_loss:.4f}, current {current_loss:.4f} "
        f"({current['revision'][:7]})"
    )
    if new_loss > current_loss:
        raise SystemExit("The new model is worse than the current one. Keep the current one.")
    if "--upload" in sys.argv:
        api = HfApi(token=os.environ["HF_TOKEN"])
        if not api.model_info(REPO).private:
            raise SystemExit(f"{REPO} is public, not uploading")
        commit = api.upload_folder(
            folder_path=out,
            repo_id=REPO,
            allow_patterns=["model.json", "metrics.json"],
            commit_message=f"retrain through {metrics['refit']['through']}",
        )
        print("uploaded. To promote, set REVISION in api/tools/predict.py to", commit.oid)
