from functools import cache
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
import os

# database connections, opened on the first query so the memory snapshot holds none
@cache
def pool():
    return ConnectionPool(
        os.environ["NBA_READ_DATABASE_URL"],
        min_size = 1,
        max_size = 4,
        # supabase's pooler cannot keep prepared statements
        kwargs = {"row_factory": dict_row, "connect_timeout": 10, "prepare_threshold": None},
        check = ConnectionPool.check_connection,  # replaces closed connections
        open = True)

# run one read-only query and return rows as dicts
def query(sql, params = None):
    with pool().connection() as connection:
        # local, so it ends with the transaction
        connection.execute("set local statement_timeout = '10s'")
        return connection.execute(sql, params).fetchall()
