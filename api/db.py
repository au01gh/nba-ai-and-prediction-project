import os

import psycopg
from psycopg.rows import dict_row


def query(sql, params=None):
    """Run one query as the read-only nba_reader login and return rows as dicts."""
    with psycopg.connect(
        os.environ["NBA_READER_URL"], connect_timeout=10, row_factory=dict_row
    ) as conn:
        conn.execute("set statement_timeout = '10s'")
        return conn.execute(sql, params).fetchall()
