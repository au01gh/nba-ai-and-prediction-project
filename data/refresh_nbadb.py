"""Add the current season's newest games to games and team_box.

Reads the Eoin Moore dataset straight from Kaggle, which updates every night. Needs
NBA_WRITE_DATABASE_URL. Safe to rerun: existing rows are updated.
Run with: python data/refresh_nbadb.py
"""

import os

import psycopg
from dotenv import load_dotenv

from load_nbadb import upsert
from trim_raw import check, read, trim

if __name__ == "__main__":
    load_dotenv()
    tables = trim(read("TeamHistories.csv"), read("Games.csv"), read("TeamStatistics.csv"))
    check(*tables)
    _, games, box = tables
    games = games[games.season == games.season.max()]
    box = box[box.game_id.isin(games.game_id)]
    with psycopg.connect(os.environ["NBA_WRITE_DATABASE_URL"]) as conn, conn.cursor() as cur:
        upsert(cur, "games", ["game_id"], games)
        upsert(cur, "team_box", ["game_id", "team_id"], box)
    print("newest game:", games.game_date.max())
