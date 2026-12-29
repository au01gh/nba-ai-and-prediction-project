# checks the daily caps with a made-up user
#
# run from api/ with: python -m tests.test_limits

from dotenv import load_dotenv
import uuid

load_dotenv()

from db import query
import limits

user_id, other_id = str(uuid.uuid4()), str(uuid.uuid4())
limits.LIMITS = {"questions_per_user": 2, "questions_per_day": 1000}

try:
    row_id, questions_left = limits.start_question(user_id)
    assert questions_left == 1
    limits.give_back(row_id)  # a failed question is free
    assert limits.start_question(user_id)[1] == 1
    assert limits.start_question(user_id)[1] == 0

    try:
        limits.start_question(user_id)
        raise AssertionError("third question allowed")
    except limits.LimitReached as e:
        assert e.questions_left == 0 and "2 questions" in str(e)

    assert limits.start_question(other_id)[1] == 1  # each visitor has their own count

    total = query(f"select count(*) as n from question_log where asked_at >= {limits.TODAY}")
    limits.LIMITS = {"questions_per_user": 1000, "questions_per_day": total[0]["n"]}

    try:
        limits.start_question(other_id)
        raise AssertionError("total cap not applied")
    except limits.LimitReached as e:
        assert "out of questions" in str(e)
finally:
    query("delete from question_log where user_id in (%s, %s) returning id", (user_id, other_id))

print("ok")
