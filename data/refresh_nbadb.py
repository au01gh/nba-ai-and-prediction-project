# add the current season's newest games from kaggle
#
# run from the repo root with: python data/refresh_nbadb.py

from dotenv import load_dotenv
from load_nbadb import upsert
from trim_raw import check, read, trim
import os
import psycopg

if __name__ == "__main__":
    load_dotenv()
    tables = trim(read("TeamHistories.csv"), read("Games.csv"), read("TeamStatistics.csv"))
    check(*tables)
    _, games, box = tables
    games = games[games.season == games.season.max()]
    box = box[box.game_id.isin(games.game_id)]

    with (
        psycopg.connect(os.environ["NBA_WRITE_DATABASE_URL"]) as connection,
        connection.cursor() as cursor
    ):
        upsert(cursor, "games", ["game_id"], games)
        upsert(cursor, "team_box", ["game_id", "team_id"], box)

    print("newest game:", games.game_date.max())
