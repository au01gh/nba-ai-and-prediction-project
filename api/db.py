import os
from functools import cache

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool


@cache
def pool():
    """Connections kept open between queries, so a tool call skips the TLS handshake.

    Opened on the first query, not at import, so Modal's memory snapshot holds no connections.
    """
    return ConnectionPool(
        os.environ["NBA_READ_DATABASE_URL"],
        min_size=1,
        max_size=4,
        # No prepared statements: Supabase's transaction pooler cannot keep them.
        kwargs={"row_factory": dict_row, "connect_timeout": 10, "prepare_threshold": None},
        check=ConnectionPool.check_connection,  # replaces a connection Supabase closed
        open=True,
    )


def query(sql, params=None):
    """Run one query as the read-only nba_reader login and return rows as dicts."""
    with pool().connection() as conn:
        # local: only for this transaction, so it holds behind any Supabase pooler mode.
        conn.execute("set local statement_timeout = '10s'")
        return conn.execute(sql, params).fetchall()
