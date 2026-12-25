"""Checks the schedule and clutch scripts on made-up data. Run with: python data/test_scripts.py"""

from datetime import date

import pandas as pd

from load_clutch import COLUMNS, late_scores, summarize
from schedule_update import season_file, trim_schedule

assert season_file(date(2026, 12, 20)) == "LeagueSchedule26_27.csv"
assert season_file(date(2027, 9, 30)) == "LeagueSchedule26_27.csv"
assert season_file(date(2027, 10, 1)) == "LeagueSchedule27_28.csv"

# Preseason games (ID prefix 001) and games without real teams yet are left out.
raw = pd.DataFrame(
    {
        "gameId": ["22600001", "12600001", "22601202"],
        "gameDateTimeEst": ["2026-10-20 19:30:00"] * 3,
        "homeTeamId": [1, 1, 0],
        "awayTeamId": [2, 2, 0],
    }
)
assert trim_schedule(raw, [1, 2]).game_id.tolist() == ["0022600001"]


def play(game, clock, kind, team, home, away, result=None, location=None):
    values = [game, 4, clock, None, 0, kind, team, None, location, home, away, result]
    return dict(zip(COLUMNS, values, strict=True))


plays = [
    # Game 1: within 5 with 5:00 left. The home team makes 1 of 2 shots, the visitors lose the ball.
    play("22600001", "PT06M00.00S", "2pt", 1, 90, 88, "Made"),
    play("22600001", "PT04M00.00S", "Missed Shot", 1, 0, 0, "Missed"),  # 0-0 means blank
    play("22600001", "PT03M00.00S", "Turnover", 0, 0, 0, location="v"),
    play("22600001", "PT02M00.00S", "3pt", 1, 98, 88, ": Made"),
    play("22600001", "PT01M00.00S", "2pt", 1, 100, 88, "Made"),  # lead is 10, no longer clutch
    # Game 2: the lead only drops to 5 at the final buzzer, so it is not a clutch game.
    play("22600002", "PT06M00.00S", "2pt", 1, 90, 82, "Made"),
    play("22600002", "PT00M00.00S", "3pt", 2, 90, 85, "Made"),
    play("22600002", "PT00M00.00S", "period", None, 90, 85),
]
games = pd.DataFrame(
    {
        "game_id": ["0022600001", "0022600002"],
        "season": "2026-27",
        "game_date": [date(2026, 10, 20), date(2026, 10, 21)],
        "home_team_id": 1,
        "away_team_id": 2,
        "home_pts": [100, 90],
        "away_pts": [88, 85],
    }
)
plays = pd.DataFrame(plays).assign(game_id=lambda p: "00" + p.gameId)
plays["orderNumber"] = plays.orderNumber.astype(float)
got = summarize(plays, games).set_index("team_id")
assert got.games.tolist() == [1, 1] and got.wins.tolist() == [1, 0], got
assert got.fg_pct[1] == 0.5 and got.turnovers.tolist() == [0, 1], got

# The score at 5:00, then only the plays that changed it.
got = late_scores(plays, games)
assert got.values.tolist() == [
    ["0022600001", 300, 90, 88],
    ["0022600001", 120, 98, 88],
    ["0022600001", 60, 100, 88],
    ["0022600002", 300, 90, 82],
    ["0022600002", 0, 90, 85],
], got
print("ok")
