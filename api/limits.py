"""daily question caps"""

from pathlib import Path

import yaml

from db import pool, query

LIMITS = yaml.safe_load((Path(__file__).parent / "limits.yaml").read_text())
PACIFIC = "'America/Los_Angeles'"
TODAY = f"date_trunc('day', now() at time zone {PACIFIC}) at time zone {PACIFIC}"  # midnight


class LimitReached(Exception):
    """the message for the visitor and their questions left"""

    def __init__(self, text, questions_left):
        super().__init__(text)
        self.questions_left = questions_left


def start_question(user_id):
    """count one question and return its row id and the questions left"""
    questions_per_user = LIMITS["questions_per_user"]
    questions_per_day = LIMITS["questions_per_day"]
    with pool().connection() as conn:
        conn.execute("set local statement_timeout = '10s'")
        # one check at a time, so two tabs cannot both take the last question
        conn.execute("select pg_advisory_xact_lock(8252026)")
        used = conn.execute(
            "select count(*) as day_questions,"
            " count(*) filter (where user_id = %s) as user_questions"
            f" from question_log where asked_at >= {TODAY}",
            (user_id,),
        ).fetchone()
        if used["user_questions"] >= questions_per_user:
            text = f"You have used today's {questions_per_user} questions. Come back tomorrow!"
            raise LimitReached(text, 0)
        if used["day_questions"] >= questions_per_day:
            raise LimitReached(
                "Courtside is out of questions for today. Come back tomorrow!",
                questions_per_user - used["user_questions"],
            )
        row = conn.execute(
            "insert into question_log (user_id) values (%s) returning id", (user_id,)
        ).fetchone()
    return row["id"], questions_per_user - used["user_questions"] - 1


def give_back(row_id):
    """uncount a question that failed"""
    query("delete from question_log where id = %s returning id", (row_id,))
