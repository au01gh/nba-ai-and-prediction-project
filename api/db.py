import os
from functools import cache

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool


@cache
def pool():
    """database connections, opened on the first query so the memory snapshot holds none"""
    return ConnectionPool(
        os.environ["NBA_READ_DATABASE_URL"],
        min_size = 1,
        max_size = 4,
        # Supabase's pooler cannot keep prepared statements
        kwargs = {"row_factory": dict_row, "connect_timeout": 10, "prepare_threshold": None},
        check = ConnectionPool.check_connection,  # replaces closed connections
        open = True,
    )


def query(sql, params = None):
    """run one read-only query and return rows as dicts"""
    with pool().connection() as conn:
        # local, so it ends with the transaction
        conn.execute("set local statement_timeout = '10s'")
        return conn.execute(sql, params).fetchall()
