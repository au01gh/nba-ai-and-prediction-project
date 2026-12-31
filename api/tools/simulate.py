# play out the rest of a season and its playoffs with the win model

from collections import defaultdict
from features import FEATURES, MIN_GAMES
import numpy as np
import xgboost as xgb

EAST = [
    "ATL", "BOS", "BKN", "CHA", "CHI", "CLE", "DET", "IND", "MIA", "MIL", "NYK", "ORL", "PHI",
    "TOR", "WAS"
]
RUNS = 10_000

# the chance each team (row) beats each other team (column) at home, both on a day of rest
def matchups(games, ids, booster):
    past = defaultdict(list)

    for g in games:
        past[g["home_team_id"]].append((g["home_pts"], g["away_pts"]))
        past[g["away_team_id"]].append((g["away_pts"], g["home_pts"]))

    if min(len(past[i]) for i in ids) < MIN_GAMES:
        raise ValueError("Every team needs 5 games this season before the title can be estimated.")

    form = []

    for i in ids:
        pts, allowed = np.array(past[i], dtype = float).T
        # the whole season predicts champions better than the last 10 games
        win_pct = (pts > allowed).mean()
        form.append(
            {
                "win_pct": win_pct,
                "last10_win_pct": win_pct,
                "last10_pts": pts.mean(),
                "last10_pts_allowed": allowed.mean(),
                "rest_days": 1
            })

    rows = [
        [(home if f.startswith("home") else away)[f.split("_", 1)[1]] for f in FEATURES]
        for home in form
        for away in form
    ]
    trees = (0, int(booster.attr("best_iteration")) + 1)
    chances = booster.predict(xgb.DMatrix(rows, feature_names = FEATURES), iteration_range = trees)
    return chances.reshape(len(ids), len(ids)).astype(float)

# the top team's chance of winning a best of 7 it has home court in, from the games won so far
def series_chance(home, away, top_wins = 0, low_wins = 0):
    if top_wins == 4 or low_wins == 4:
        return float(top_wins == 4)

    # games 1, 2, 5, and 7 are at the top team
    p = home if top_wins + low_wins in (0, 1, 4, 6) else away
    win = series_chance(home, away, top_wins + 1, low_wins)
    lose = series_chance(home, away, top_wins, low_wins + 1)
    return p * win + (1 - p) * lose

# play the games left and the playoffs many times and count how often each team gets there
def simulate(chance, wins, left, east, runs = RUNS):
    rng = np.random.default_rng(0)  # the same question gets the same answer
    teams, run = len(wins), np.arange(runs)
    total = np.tile(np.asarray(wins, dtype = float), (runs, 1))

    for home, away in left:
        won = rng.random(runs) < chance[home, away]
        total[:, home] += won
        total[:, away] += ~won

    # shortcut: ties are broken at random, use the nba's tiebreakers if close races matter
    order = total + rng.random((runs, teams)) / 2

    def game(home, away):
        won = rng.random(runs) < chance[home, away]
        return np.where(won, home, away), np.where(won, away, home)

    # best of 7, with games 1, 2, 5, and 7 at the better record
    def series(a, b):
        ahead = order[run, a] > order[run, b]
        top, low = np.where(ahead, a, b), np.where(ahead, b, a)
        won = rng.binomial(4, chance[top, low]) + rng.binomial(3, 1 - chance[low, top])
        return np.where(won >= 4, top, low)

    made, champions = np.zeros(teams), []

    for side in (np.flatnonzero(east), np.flatnonzero(~east)):
        seeds = side[np.argsort(-order[:, side], axis = 1)].T
        # the play-in
        seventh, loser = game(seeds[6], seeds[7])
        eighth, _ = game(loser, game(seeds[8], seeds[9])[0])
        s = [*seeds[:6], seventh, eighth]
        made += np.bincount(np.concatenate(s), minlength = teams)
        top = series(series(s[0], s[7]), series(s[3], s[4]))
        bottom = series(series(s[1], s[6]), series(s[2], s[5]))
        champions.append(series(top, bottom))

    return {
        "expected_wins": total.mean(axis = 0),
        "playoffs": made / runs,
        "conference": np.bincount(np.concatenate(champions), minlength = teams) / runs,
        "title": np.bincount(series(*champions), minlength = teams) / runs
    }
