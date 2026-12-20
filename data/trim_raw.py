"""Download the Eoin Moore dataset and keep regular season games from 2010-11 on.

Writes teams, games and team_box as Parquet to data/out, then uploads them to the
private Hugging Face dataset nba-ai-and-prediction-project.
Needs HF_TOKEN in .env or the environment.
Run with: python data/trim_raw.py
"""

import os
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
from huggingface_hub import HfApi

SOURCE = (
    "https://www.kaggle.com/api/v1/datasets/download/"
    "eoinamoore/historical-nba-data-and-player-box-scores/"
)
OUT = Path(__file__).parent / "out"
BOX_COLUMNS = {
    "teamScore": "pts",
    "fieldGoalsMade": "fgm",
    "fieldGoalsAttempted": "fga",
    "threePointersMade": "fg3m",
    "threePointersAttempted": "fg3a",
    "freeThrowsMade": "ftm",
    "freeThrowsAttempted": "fta",
    "reboundsOffensive": "oreb",
    "reboundsDefensive": "dreb",
    "assists": "ast",
    "turnovers": "tov",
}


def read(name):
    return pd.read_csv(SOURCE + name, dtype={"gameId": str}, low_memory=False)


def regular_season(df):
    """Game IDs look like 0022500651: 002 is regular season, 25 is 2025-26."""
    # The gameType label is blank for most of 2021-22, so use the ID instead.
    game_id = df.gameId.str.zfill(10)
    year = game_id.str[3:5].astype(int)
    df = df.assign(game_id=game_id, year=year)
    return df[game_id.str.startswith("002") & year.between(10, 45)]


def trim(histories, raw_games, raw_box):
    g = regular_season(raw_games)
    # 2100 means still active. Matching on games drops the All-Star teams.
    teams = histories[histories.teamId.isin(g.hometeamId) & (histories.seasonActiveTill == 2100)]
    teams = pd.DataFrame(
        {
            "team_id": teams.teamId,
            "name": teams.teamCity + " " + teams.teamName,
            # The source says SAN for the Spurs. Everyone else says SAS.
            "abbreviation": teams.teamAbbrev.str.strip().replace("SAN", "SAS"),
        }
    )

    games = pd.DataFrame(
        {
            "game_id": g.game_id,
            "game_date": pd.to_datetime(g.gameDateTimeEst).dt.date,
            "season": g.year.map(lambda y: f"20{y}-{y + 1}"),
            "home_team_id": g.hometeamId,
            "away_team_id": g.awayteamId,
            "home_pts": g.homeScore,
            "away_pts": g.awayScore,
        }
    )

    b = regular_season(raw_box)
    b = b[b.teamId.isin(teams.team_id)]  # postponed games leave an extra row with team 0
    box = b.rename(columns={"teamId": "team_id", **BOX_COLUMNS})
    box["is_home"] = box.home == 1
    box = box[["game_id", "team_id", "is_home", *BOX_COLUMNS.values()]]

    # Source error: listed as 90-90, but Memphis won 91-90 by its quarters and shooting line.
    games.loc[games.game_id == "0021000028", "away_pts"] = 91
    box.loc[(box.game_id == "0021000028") & ~box.is_home, "pts"] = 91

    games["home_win"] = (games.home_pts > games.away_pts).astype(int)
    box = box.astype({c: int for c in BOX_COLUMNS.values()})  # fails if a stat is missing
    return teams, games, box


def check(teams, games, box):
    assert len(teams) == 30 and teams.abbreviation.is_unique
    assert games.game_id.is_unique and (games.home_pts != games.away_pts).all()
    assert set(games.home_team_id) | set(games.away_team_id) <= set(teams.team_id)
    # Every game has one home row and one away row whose points match the final score.
    assert len(box) == 2 * len(games)
    for side, is_home in (("home", True), ("away", False)):
        merged = games.merge(
            box[box.is_home == is_home],
            left_on=["game_id", f"{side}_team_id"],
            right_on=["game_id", "team_id"],
            validate="one_to_one",
        )
        assert len(merged) == len(games) and (merged.pts == merged[f"{side}_pts"]).all()


def upload():
    api = HfApi(token=os.environ["HF_TOKEN"])
    repo = f"{api.whoami()['name']}/nba-ai-and-prediction-project"
    api.create_repo(repo, repo_type="dataset", private=True, exist_ok=True)
    # exist_ok skips the private flag when the repo is already there.
    if not api.dataset_info(repo).private:
        raise SystemExit(f"{repo} is public, not uploading")
    api.upload_folder(
        folder_path=OUT,
        repo_id=repo,
        repo_type="dataset",
        allow_patterns="*.parquet",
        commit_message="upload data using huggingface_hub",
    )
    print("uploaded to", repo)


if __name__ == "__main__":
    load_dotenv()
    tables = trim(read("TeamHistories.csv"), read("Games.csv"), read("TeamStatistics.csv"))
    check(*tables)
    OUT.mkdir(exist_ok=True)
    for name, table in zip(("teams", "games", "team_box"), tables, strict=True):
        table.to_parquet(OUT / f"{name}.parquet", index=False)
        print(f"{name}: {len(table)} rows")
    games = tables[1]
    print(games.groupby("season").size().to_string())
    print("newest game:", games.game_date.max())
    upload()
