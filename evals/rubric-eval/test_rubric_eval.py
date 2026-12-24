"""Checks rubric picking and scoring.
Run from the repo root with: api/.venv/bin/python evals/rubric-eval/test_rubric_eval.py
"""

from pathlib import Path

import yaml
from rubric_eval import criteria_for, score

HERE = Path(__file__).resolve().parent
rubrics = yaml.safe_load((HERE / "rubrics.yaml").read_text())
questions = {q["id"]: q for q in yaml.safe_load((HERE.parent / "questions.yaml").read_text())}


def sets(qid):
    return {c["criterion"] for c in criteria_for(questions[qid], rubrics)}


def names(*set_names):
    return {c["criterion"] for n in set_names for c in rubrics["sets"][n]}


# Every question gets criteria, and the sets follow its category and flags.
assert all(criteria_for(q, rubrics) for q in questions.values())
assert sets("s01") >= names("answer") and sets("d01") == names("answer", "live")
assert sets("p01") == names("answer", "live", "prediction")
assert sets("p04") == names("answer")  # model info is about a finished season
assert sets("n02") > names("news") and sets("n01") > names("news")  # with their extras
assert sets("o01") == names("refusal")
assert all(i in questions for i in rubrics["extra"]), "an extra names a question that is gone"
assert sum(len(criteria_for(q, rubrics)) for q in questions.values()) == 200

# Score: earned over positive points possible, kept between 0 and 1.
good, bad = {"points": 5, "met": True}, {"points": -5, "met": True}
assert score([good, {"points": 5, "met": False}]) == 0.5
assert score([good, bad]) == 0  # a bad thing cancels the good
assert score([{"points": 5, "met": False}, bad]) == 0  # never below 0
assert score([bad]) is None  # nothing positive to earn
print("ok")
