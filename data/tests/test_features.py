"""checks the model's inputs on made-up games

run from data/ with: python -m tests.test_features
"""

from datetime import date, timedelta

from features import FEATURES, build_features


def game(n, day, home, away, home_pts, away_pts, season = "2025-26"):
    return {
        "game_id": f"{n:010}",
        "game_date": date(2025, 11, 1) + timedelta(days = day),
        "season": season,
        "home_team_id": home,
        "away_team_id": away,
        "home_pts": home_pts,
        "away_pts": away_pts,
    }


# team 1 hosts team 2 every other day
games = [game(1, 0, 1, 2, 50, 100)] + [game(n, 2 * n, 1, 2, 100 + n, 90 + n) for n in range(2, 13)]
games.append(game(13, 25, 2, 1, 80, 120))  # the day after game 12, at team 2
rows = {r["game_id"]: r for r in build_features(games)}
assert sorted(rows) == [f"{n:010}" for n in range(6, 14)], "each team's first 5 games are dropped"

# worked out by hand
last = rows["0000000013"]
assert [round(last[f], 4) for f in FEATURES] == [
    *(0.0833, 0, 97.5, 107.5, 0),
    *(0.9167, 1, 107.5, 97.5, 0),
], last
assert last["home_win"] == 0

# a result never changes its own inputs
changed = [{**g, "home_pts": 0} if g["game_id"] == "0000000010" else g for g in games]
for r in build_features(changed):
    before = rows[r["game_id"]]
    same = all(r[f] == before[f] for f in FEATURES)
    assert same == (r["game_id"] <= "0000000010"), r
    assert r["home_win"] == (0 if r["game_id"] == "0000000010" else before["home_win"])

# a game with no score yet gets the same inputs
future = {**games[-1], "home_pts": None, "away_pts": None}
assert build_features([*games[:-1], future])[-1] == {**last, "home_win": None}

# a new season starts from nothing
assert len(build_features([*games, game(14, 400, 1, 2, 100, 90, "2026-27")])) == len(rows)
print("ok")
