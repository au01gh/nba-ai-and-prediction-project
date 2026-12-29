# daily question caps

from pathlib import Path
from db import pool, query
import yaml

LIMITS = yaml.safe_load((Path(__file__).parent / "limits.yaml").read_text())
PACIFIC = "'America/Los_Angeles'"
TODAY = f"date_trunc('day', now() at time zone {PACIFIC}) at time zone {PACIFIC}"  # midnight

# the message for the visitor and their questions left
class LimitReached(Exception):
    def __init__(self, text, questions_left):
        super().__init__(text)
        self.questions_left = questions_left

# count one question and return its row id and the questions left
def start_question(user_id):
    questions_per_user = LIMITS["questions_per_user"]
    questions_per_day = LIMITS["questions_per_day"]

    with pool().connection() as connection:
        connection.execute("set local statement_timeout = '10s'")

        # one check at a time, so two tabs cannot both take the last question
        connection.execute("select pg_advisory_xact_lock(8252026)")

        sql = f"""
            select count(*) as day_questions,
                   count(*) filter (where user_id = %s) as user_questions
            from question_log
            where asked_at >= {TODAY}
        """
        used = connection.execute(sql, (user_id,)).fetchone()

        if used["user_questions"] >= questions_per_user:
            text = f"You have used today's {questions_per_user} questions. Come back tomorrow!"
            raise LimitReached(text, 0)

        if used["day_questions"] >= questions_per_day:
            raise LimitReached(
                "Courtside is out of questions for today. Come back tomorrow!",
                questions_per_user - used["user_questions"])

        sql = "insert into question_log (user_id) values (%s) returning id"
        row = connection.execute(sql, (user_id,)).fetchone()

    return row["id"], questions_per_user - used["user_questions"] - 1

# uncount a question that failed
def give_back(row_id):
    query("delete from question_log where id = %s returning id", (row_id,))
