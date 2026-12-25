"""The daily caps in limits.yaml, counted in the question_log table."""

from pathlib import Path

import yaml

from db import pool, query

LIMITS = yaml.safe_load((Path(__file__).parent / "limits.yaml").read_text())
PACIFIC = "'America/Los_Angeles'"
TODAY = f"date_trunc('day', now() at time zone {PACIFIC}) at time zone {PACIFIC}"  # midnight


class LimitReached(Exception):
    """The words to show the visitor, and how many questions they have left."""

    def __init__(self, text, left):
        super().__init__(text)
        self.left = left


def start_question(user):
    """Count one question for this user. Returns the row id and the questions they have left."""
    mine_max, total_max = LIMITS["per_user_per_day"], LIMITS["total_per_day"]
    with pool().connection() as conn:
        conn.execute("set local statement_timeout = '10s'")
        # One check at a time, so two tabs cannot both take the last question.
        conn.execute("select pg_advisory_xact_lock(8252026)")
        used = conn.execute(
            "select count(*) as total, count(*) filter (where user_id = %s) as mine"
            f" from question_log where asked_at >= {TODAY}",
            (user,),
        ).fetchone()
        if used["mine"] >= mine_max:
            text = f"You have used today's {mine_max} questions. Come back tomorrow!"
            raise LimitReached(text, 0)
        if used["total"] >= total_max:
            raise LimitReached(
                "Courtside is out of questions for today. Come back tomorrow!",
                mine_max - used["mine"],
            )
        row = conn.execute(
            "insert into question_log (user_id) values (%s) returning id", (user,)
        ).fetchone()
    return row["id"], mine_max - used["mine"] - 1


def give_back(row_id):
    """A question that failed before any answer does not count."""
    query("delete from question_log where id = %s returning id", (row_id,))
