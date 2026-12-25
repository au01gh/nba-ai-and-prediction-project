"""Checks the daily caps against the real question_log table, with a made-up user.

Needs NBA_READ_DATABASE_URL. Run from api/ with: python -m tests.test_limits
"""

import uuid

from dotenv import load_dotenv

load_dotenv()

import limits  # noqa: E402
from db import query  # noqa: E402

user, other = str(uuid.uuid4()), str(uuid.uuid4())
limits.LIMITS = {"per_user_per_day": 2, "total_per_day": 1000}
try:
    first, left = limits.start_question(user)
    assert left == 1
    limits.give_back(first)  # a failed question is free
    assert limits.start_question(user)[1] == 1
    assert limits.start_question(user)[1] == 0
    try:
        limits.start_question(user)
        raise AssertionError("third question allowed")
    except limits.LimitReached as e:
        assert e.left == 0 and "2 questions" in str(e)
    assert limits.start_question(other)[1] == 1  # each visitor has their own count

    total = query(f"select count(*) as n from question_log where asked_at >= {limits.TODAY}")
    limits.LIMITS = {"per_user_per_day": 1000, "total_per_day": total[0]["n"]}
    try:
        limits.start_question(other)
        raise AssertionError("total cap not applied")
    except limits.LimitReached as e:
        assert "out of questions" in str(e)
finally:
    query("delete from question_log where user_id in (%s, %s) returning id", (user, other))

print("ok")
