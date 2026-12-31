# load playoff, play-in, and nba cup games since 2010-11
#
# run from the repo root with: python data/load_postseason.py

from dotenv import load_dotenv
from load_nbadb import upsert
from trim_raw import read
import os
import pandas as pd
import psycopg

EVENTS = {"004": "playoffs", "005": "play-in", "006": "cup"}
PLAYOFF_ROUNDS = {
    "1": "first round",
    "2": "conference semifinals",
    "3": "conference finals",
    "4": "Finals"
}

# cup games before the championship are regular season games too
def trim_postseason(raw):
    game_id = raw.gameId.str.zfill(10)
    g = raw.assign(game_id = game_id, kind = game_id.str[:3], year = game_id.str[3:5].astype(int))
    g = g[g.year.between(10, 45)]
    labels = g.gameLabel.fillna("") + g.gameType.fillna("")
    is_cup = g.kind.eq("002") & labels.str.contains("Cup")
    g = g[g.kind.isin(list(EVENTS)) | is_cup].sort_values(["gameDateTimeEst", "game_id"])

    event = g.kind.map(EVENTS).fillna("cup")
    step = g.gameSubLabel.fillna("").str.extract("(Group|Quarterfinal|Semifinal)")[0].str.lower()
    # the first cup has no rounds, but its last 6 games were 4 quarterfinals and 2 semifinals
    first_cup = g.index[g.kind.eq("002") & g.year.eq(23)]

    if len(first_cup):
        step[first_cup] = "group"
        step[first_cup[-6:-2]] = "quarterfinal"
        step[first_cup[-2:]] = "semifinal"

    step = step.mask(g.kind.eq("006"), "championship").mask(g.kind.eq("005"), "play-in")
    step = step.mask(g.kind.eq("004"), g.game_id.str[7].map(PLAYOFF_ROUNDS))

    return pd.DataFrame(
        {
            "game_id": g.game_id,
            "game_date": pd.to_datetime(g.gameDateTimeEst).dt.date,
            "season": g.year.map(lambda y: f"20{y}-{y + 1}"),
            "event": event,
            "round": step,
            "home_team_id": g.hometeamId,
            "away_team_id": g.awayteamId,
            "home_pts": g.homeScore.astype(int),
            "away_pts": g.awayScore.astype(int)
        })

def check_postseason(games):
    assert games.game_id.is_unique and not games.isna().any().any()
    assert (games.home_pts != games.away_pts).all()
    # every finished season has one champion with 4 wins
    finals = games[games["round"].eq("Finals")]
    winner = finals.home_team_id.where(finals.home_pts > finals.away_pts, finals.away_team_id)
    wins = finals.groupby(["season", winner]).size().groupby("season").max()
    assert (wins[wins.index < games.season.max()] == 4).all(), wins

if __name__ == "__main__":
    load_dotenv()
    games = trim_postseason(read("Games.csv"))
    check_postseason(games)

    with (
        psycopg.connect(os.environ["NBA_WRITE_DATABASE_URL"]) as connection,
        connection.cursor() as cursor
    ):
        upsert(cursor, "postseason", ["game_id"], games)
