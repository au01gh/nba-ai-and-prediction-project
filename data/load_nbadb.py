"""Load teams, games and team_box from the private Hugging Face dataset into Postgres.

Safe to rerun: existing rows are updated. Needs HF_TOKEN and NBA_WRITE_DATABASE_URL, and the
tables from infra/migrations/001_core.sql.
Run with: python data/load_nbadb.py
"""

import os

import pandas as pd
import psycopg
from dotenv import load_dotenv
from huggingface_hub import hf_hub_download
from psycopg import sql

REPO = "au01hf/nba-ai-and-prediction-project"
TABLES = {"teams": ["team_id"], "games": ["game_id"], "team_box": ["game_id", "team_id"]}


def upsert(cur, table, keys, df):
    names = {"table": sql.Identifier(table), "temp": sql.Identifier(f"new_{table}")}
    cols = sql.SQL(", ").join(map(sql.Identifier, df.columns))
    updates = sql.SQL(", ").join(
        sql.SQL("{c} = excluded.{c}").format(c=sql.Identifier(c))
        for c in df.columns
        if c not in keys
    )
    cur.execute(sql.SQL("create temp table {temp} (like {table}) on commit drop").format(**names))
    with cur.copy(sql.SQL("copy {temp} ({cols}) from stdin").format(cols=cols, **names)) as copy:
        for row in df.itertuples(index=False):
            copy.write_row(row)
    cur.execute(
        sql.SQL(
            "insert into {table} ({cols}) select {cols} from {temp} "
            "on conflict ({keys}) do update set {updates}"
        ).format(
            cols=cols,
            keys=sql.SQL(", ").join(map(sql.Identifier, keys)),
            updates=updates,
            **names,
        )
    )
    print(f"{table}: {cur.rowcount} rows written")


if __name__ == "__main__":
    load_dotenv()
    # One transaction, so a failure leaves the old data in place.
    with psycopg.connect(os.environ["NBA_WRITE_DATABASE_URL"]) as conn, conn.cursor() as cur:
        for table, keys in TABLES.items():
            path = hf_hub_download(
                REPO, f"{table}.parquet", repo_type="dataset", token=os.environ["HF_TOKEN"]
            )
            upsert(cur, table, keys, pd.read_parquet(path))
        cur.execute("select season, count(*) from games group by season order by season")
        for season, count in cur:
            print(season, count)
