# checks the schedule and clutch scripts on made-up data
#
# run from data/ with: python -m tests.test_scripts

from datetime import date
from load_clutch import COLUMNS, late_scores, summarize
from load_postseason import trim_postseason
from schedule_update import season_file, trim_schedule
import pandas as pd

assert season_file(date(2026, 12, 20)) == "LeagueSchedule26_27.csv"
assert season_file(date(2027, 9, 30)) == "LeagueSchedule26_27.csv"
assert season_file(date(2027, 10, 1)) == "LeagueSchedule27_28.csv"

# preseason games and games without real teams are left out
raw = pd.DataFrame(
    {
        "gameId": ["22600001", "12600001", "22601202"],
        "gameDateTimeEst": ["2026-10-20 19:30:00"] * 3,
        "homeTeamId": [1, 1, 0],
        "awayTeamId": [2, 2, 0]
    })
assert trim_schedule(raw, [1, 2]).game_id.tolist() == ["0022600001"]

# playoff, play-in, and cup games, without regular season and preseason games
rows = [
    ("42500405", None, "NBA Finals", "Game 5"),
    ("52500101", None, "East Play-In", None),
    ("62500001", None, "Emirates NBA Cup", "Championship"),
    ("22500900", None, "Emirates NBA Cup", "East Group A"),
    ("22500901", None, None, None),
    ("12500001", None, None, None)
]
raw = pd.DataFrame(rows, columns = ["gameId", "gameType", "gameLabel", "gameSubLabel"]).assign(
    gameDateTimeEst = "2026-01-01 19:30:00",
    hometeamId = 1,
    awayteamId = 2,
    homeScore = 100.0,
    awayScore = 90.0)
got = trim_postseason(raw).set_index("game_id")
assert got["round"].to_dict() == {
    "0042500405": "Finals",
    "0052500101": "play-in",
    "0062500001": "championship",
    "0022500900": "group"
}, got
assert got.event["0022500900"] == "cup" and got.season.unique().tolist() == ["2025-26"]

def play(game, clock, kind, team, home, away, result = None, location = None):
    values = [game, 4, clock, None, 0, kind, team, None, location, home, away, result]
    return dict(zip(COLUMNS, values, strict = True))

plays = [
    # game 1 is within 5 with 5:00 left
    play("22600001", "PT06M00.00S", "2pt", 1, 90, 88, "Made"),
    play("22600001", "PT04M00.00S", "Missed Shot", 1, 0, 0, "Missed"),  # 0-0 means blank
    play("22600001", "PT03M00.00S", "Turnover", 0, 0, 0, location = "v"),
    play("22600001", "PT02M00.00S", "3pt", 1, 98, 88, ": Made"),
    play("22600001", "PT01M00.00S", "2pt", 1, 100, 88, "Made"),  # lead is 10, no longer clutch
    # game 2 only gets close at the final buzzer
    play("22600002", "PT06M00.00S", "2pt", 1, 90, 82, "Made"),
    play("22600002", "PT00M00.00S", "3pt", 2, 90, 85, "Made"),
    play("22600002", "PT00M00.00S", "period", None, 90, 85)
]
games = pd.DataFrame(
    {
        "game_id": ["0022600001", "0022600002"],
        "season": "2026-27",
        "game_date": [date(2026, 10, 20), date(2026, 10, 21)],
        "home_team_id": 1,
        "away_team_id": 2,
        "home_pts": [100, 90],
        "away_pts": [88, 85]
    })
plays = pd.DataFrame(plays).assign(game_id = lambda p: "00" + p.gameId)
plays["orderNumber"] = plays.orderNumber.astype(float)
got = summarize(plays, games).set_index("team_id")
assert got.games.tolist() == [1, 1] and got.wins.tolist() == [1, 0], got
assert got.fg_pct[1] == 0.5 and got.turnovers.tolist() == [0, 1], got

# only plays that changed the score
got = late_scores(plays, games)
assert got.values.tolist() == [
    ["0022600001", 300, 90, 88],
    ["0022600001", 120, 98, 88],
    ["0022600001", 60, 100, 88],
    ["0022600002", 300, 90, 82],
    ["0022600002", 0, 90, 85]
], got
print("ok")
