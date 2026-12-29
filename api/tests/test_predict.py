"""checks the prediction tools against the trained model

run from api/ with: python -m tests.test_predict
"""

import math
from datetime import timedelta

from dotenv import load_dotenv

load_dotenv()

from tools import predict
from tools.stats import all_teams, find_team

# the app scores the same log loss as training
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
        continue  # a team had not played 5 games yet
    won = g["home_pts"] > g["away_pts"]
    losses.append(-math.log(prob if won else 1 - prob))
assert len(losses) == count and abs(sum(losses) / len(losses) - saved) < 1e-6, (len(losses), saved)

# chance of winning at least k of 2 coin flips
assert predict.at_least([0.5, 0.5]) == [1.0, 0.75, 0.25]

# rest counts from the last scheduled game
gsw, lal = find_team("Warriors"), find_team("Lakers")
season = predict.season_games()
day = max(g["game_date"] for g in season) + timedelta(days = 3)
before = day - timedelta(days = 2)
schedule = [{"game_date": before, "home_team_id": 0, "away_team_id": gsw["team_id"]}]
row, _, _ = predict.chance(season, schedule, gsw, lal, day)
assert row["home_rest_days"] == 1, row

# the tools themselves
got = predict.get_game_prediction("Warriors", "Lakers", day.isoformat(), home_rest_days = 0)
assert 0 < got["home_win_chance"] < 1 and len(got["drivers"]) == 3, got
assert got["rest_days"]["home"] == 0, got  # the what-if is the main answer
assert "change_from_usual" in got["usual_rest"], got
outlook = predict.get_outlook("Celtics", 3)
if outlook["games"]:  # empty after the season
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
