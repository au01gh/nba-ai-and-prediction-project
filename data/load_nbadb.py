# load teams, games, and team_box from hugging face into postgres
#
# run from the repo root with: python data/load_nbadb.py

from dotenv import load_dotenv
from huggingface_hub import hf_hub_download
from psycopg import sql
import os
import pandas as pd
import psycopg

REPO = "au01hf/nba-ai-and-prediction-project"
TABLES = {"teams": ["team_id"], "games": ["game_id"], "team_box": ["game_id", "team_id"]}

def upsert(cursor, table, keys, df):
    names = {"table": sql.Identifier(table), "temp": sql.Identifier(f"new_{table}")}
    cols = sql.SQL(", ").join(map(sql.Identifier, df.columns))
    updates = sql.SQL(", ").join(
        sql.SQL("{c} = excluded.{c}").format(c = sql.Identifier(c))
        for c in df.columns
        if c not in keys)
    create = sql.SQL("create temp table {temp} (like {table}) on commit drop")
    cursor.execute(create.format(**names))

    copy_in = sql.SQL("copy {temp} ({cols}) from stdin").format(cols = cols, **names)

    with cursor.copy(copy_in) as copy:
        for row in df.itertuples(index = False):
            copy.write_row(row)

    cursor.execute(
        sql.SQL(
            "insert into {table} ({cols}) select {cols} from {temp} "
            "on conflict ({keys}) do update set {updates}"
        ).format(
            cols = cols,
            keys = sql.SQL(", ").join(map(sql.Identifier, keys)),
            updates = updates,
            **names))
    print(f"{table}: {cursor.rowcount} rows written")

if __name__ == "__main__":
    load_dotenv()

    # one transaction, so a failure keeps the old data
    with (
        psycopg.connect(os.environ["NBA_WRITE_DATABASE_URL"]) as connection,
        connection.cursor() as cursor
    ):
        for table, keys in TABLES.items():
            path = hf_hub_download(
                REPO, f"{table}.parquet", repo_type = "dataset", token = os.environ["HF_TOKEN"])
            upsert(cursor, table, keys, pd.read_parquet(path))

        cursor.execute("select season, count(*) from games group by season order by season")

        for season, count in cursor:
            print(season, count)
