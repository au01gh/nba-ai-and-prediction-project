# test the title and series chances on past seasons, each with a model that never saw that season
#
# run from the repo root with: python ml/backtest_title.py

from datetime import date
from multiprocessing import Pool
from pathlib import Path
from dotenv import load_dotenv
from huggingface_hub import hf_hub_download
import json
import os
import re
import sys
import numpy as np
import pandas as pd
import xgboost as xgb

ROOT = Path(__file__).parent.parent
sys.path[:0] = [str(ROOT / "api"), str(ROOT / "data")]
from features import FEATURES
from load_postseason import trim_postseason
from tools.simulate import EAST, matchups, series_chance, simulate
from train import PREDICT, REPO
from trim_raw import read

OUT = ROOT / "data" / "out"
DAYS = {"december 28": (0, 12, 28), "february 15": (1, 2, 15), "season end": (1, 12, 1)}

# every playoff series, before it starts and after 2 and 4 games
def season_series(post, chance, place):
    rows = []
    pairs = [frozenset(p) for p in zip(post.home_team_id, post.away_team_id, strict = True)]

    for pair, games in post.groupby(pd.Series(pairs, post.index)):
        top = games.home_team_id.iloc[0]
        low = next(t for t in pair if t != top)
        won = ((games.home_pts > games.away_pts) == (games.home_team_id == top)).tolist()

        for played in (0, 2, 4):
            if played < len(won):
                mine = sum(won[:played])
                p = series_chance(
                    chance[place[top], place[low]],
                    1 - chance[place[low], place[top]],
                    mine,
                    played - mine)
                right = p if sum(won) == 4 else 1 - p
                rows.append(
                    {"games_played": played, "log_loss": -np.log(right), "accuracy": right > 0.5})

    return rows

# the title chances on three days of one season
def one_season(job):
    season, champion, games, post, features, teams, settings = job
    ids = teams.team_id.tolist()
    place = {i: n for n, i in enumerate(ids)}
    train = features[features.season != season]
    booster = xgb.train(
        {
            "objective": "binary:logistic",
            "max_depth": settings["max_depth"],
            "learning_rate": settings["learning_rate"],
            "nthread": 1
        },
        xgb.DMatrix(train[FEATURES], train.home_win),
        settings["trees"])
    booster.set_attr(best_iteration = str(settings["trees"] - 1))
    rows = []

    for day, (years, month, number) in DAYS.items():
        cutoff = date(int(season[:4]) + years, month, number)
        played = [g for g in games if g["game_date"] < cutoff]
        left = [
            (place[g["home_team_id"]], place[g["away_team_id"]])
            for g in games
            if g["game_date"] >= cutoff
        ]

        try:
            chance = matchups(played, ids, booster)
        except ValueError:
            continue  # the season started late

        wins = np.zeros(len(ids))
        winners = [
            g["home_team_id"] if g["home_pts"] > g["away_pts"] else g["away_team_id"]
            for g in played
        ]
        np.add.at(wins, [place[w] for w in winners], 1)
        title = simulate(chance, wins, left, teams.abbreviation.isin(EAST).to_numpy())["title"]
        mine = title[place[champion]]
        rows.append(
            {
                "season": season,
                "day": day,
                "log_loss": -np.log(max(mine, 1e-4)),
                "favorite_won": mine == title.max(),
                "favorite_chance": title.max(),
                "in_top_5": (title > mine).sum() < 5,
                # the best record so far
                "best_record_won": wins[place[champion]] == wins.max()
            })

    return rows, season_series(post, chance, place)

if __name__ == "__main__":
    games = pd.read_parquet(OUT / "games.parquet")
    games["game_date"] = pd.to_datetime(games.game_date).dt.date
    teams = pd.read_parquet(OUT / "teams.parquet").sort_values("team_id")
    features = pd.concat(
        pd.read_parquet(OUT / "features" / f"{n}.parquet") for n in ("train", "validation", "test"))
    load_dotenv()
    # the settings of the model the api uses, since ml/out can hold a newer try
    revision = re.search(r'REVISION = "(\w+)"', PREDICT.read_text())[1]
    path = hf_hub_download(
        REPO, "metrics.json", revision = revision, token = os.environ["HF_TOKEN"])
    settings = json.loads(Path(path).read_text())["settings"]
    print("model settings:", settings)
    post = trim_postseason(read("Games.csv"))
    last = post[post["round"].eq("Finals")].groupby("season").tail(1)
    champions = last.home_team_id.where(last.home_pts > last.away_pts, last.away_team_id)
    jobs = [
        (
            s,
            c,
            games[games.season == s].to_dict("records"),
            post[post.season.eq(s) & post.event.eq("playoffs")],
            features,
            teams,
            settings
        )
        for s, c in zip(last.season, champions, strict = True)
    ]

    with Pool(6) as pool:
        titles, series = zip(*pool.imap(one_season, jobs), strict = True)

    got = pd.DataFrame([row for rows in titles for row in rows])
    series = pd.DataFrame([row for rows in series for row in rows])

    print(got.groupby("day", sort = False).agg(
        seasons = ("season", "size"),
        **{c: (c, "mean") for c in got.columns[2:]}).round(2).to_string())
    print(f"guessing evenly has a log loss of {np.log(30):.2f}\n")
    print(series.groupby("games_played").agg(
        series = ("accuracy", "size"),
        accuracy = ("accuracy", "mean"),
        log_loss = ("log_loss", "mean")).round(3).to_string())
