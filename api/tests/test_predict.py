"""Checks the prediction tools against the trained model.

Needs NBA_READ_DATABASE_URL and HF_TOKEN. Run from api/ with: python -m tests.test_predict
"""

import math
from datetime import date

from dotenv import load_dotenv

load_dotenv()

from tools import predict  # noqa: E402
from tools.stats import all_teams, find_team  # noqa: E402

# The app gets the same answers as training: every test-season game, through the app's code,
# scores the log loss that metrics.json saved for the model the API loads.
m = predict.metrics()
saved = m["refit"]["test_log_loss"] if "refit" in m else m["test"]["log_loss"]
count, through = m.get("test_games", {"count": 1151, "through": "9999-12-31"}).values()
games = predict.season_games(m["seasons"]["test"][0])
teams = {t["team_id"]: t for t in all_teams()}
losses = []
for g in games:
    if g["game_date"].isoformat() > through:
        continue  # played after training
    try:
        _, prob, _ = predict.chance(
            games, [], teams[g["home_team_id"]], teams[g["away_team_id"]], g["game_date"]
        )
    except ValueError:
        continue  # one of the teams had not played 5 games yet
    won = g["home_pts"] > g["away_pts"]
    losses.append(-math.log(prob if won else 1 - prob))
assert len(losses) == count and abs(sum(losses) / len(losses) - saved) < 1e-6, (len(losses), saved)

# Chance of winning at least k of 2 coin flips: 100%, 75%, 25%.
assert predict.at_least([0.5, 0.5]) == [1.0, 0.75, 0.25]

# Rest counts from the last scheduled game, even one not played yet.
gsw, lal = find_team("Warriors"), find_team("Lakers")
schedule = [{"game_date": date(2026, 12, 23), "home_team_id": 0, "away_team_id": gsw["team_id"]}]
row, _, _ = predict.chance(predict.season_games(), schedule, gsw, lal, date(2026, 12, 25))
assert row["home_rest_days"] == 1, row

# The tools themselves.
got = predict.get_game_prediction("Warriors", "Lakers", "2026-12-25", home_rest_days=0)
assert 0 < got["home_win_chance"] < 1 and len(got["drivers"]) == 3, got
assert got["rest_days"]["home"] == 0, got  # the what-if is the main answer
assert got["usual_rest"]["change_from_usual"] < 0, got  # less rest, lower chance
outlook = predict.get_outlook("Celtics", 3)
assert len(outlook["games"]) == 3, outlook
wins = sum(g["win_chance"] for g in outlook["games"])
assert outlook["expected_wins"] == round(wins, 1), outlook
assert predict.get_model_info()["test_season_scores"]["log_loss"] == round(m["test"]["log_loss"], 4)

for bad in (("Warriors", "GSW"), ("Warriors", "Lakers", "not a date")):
    try:
        predict.get_game_prediction(*bad)
        raise AssertionError(bad)
    except ValueError:
        pass
print("ok")
