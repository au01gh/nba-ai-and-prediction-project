"""Eval 2: grade saved answers by hand against rubrics.yaml, HealthBench-style.

Eval 1 (check-eval/run_eval.py) saves every answer in evals/check-eval/results/. This script
shows each one with its question, expected answer and tool results, and asks you each criterion
as y or n. No model or database calls. Grades are saved after every question in
evals/rubric-eval/grades/, so q stops and a rerun picks up where you left off. At the end it
prints the score by category and axis and adds a row to evals/rubric-eval/rubric_runs.csv.

Run from the repo root:
  api/.venv/bin/python evals/rubric-eval/rubric_eval.py evals/check-eval/results/<file>.jsonl
"""

import argparse
import csv
import json
from datetime import date
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
EVALS = HERE.parent  # questions.yaml is shared with check-eval


def criteria_for(q, rubrics):
    """The criteria for one question: its sets, picked from questions.yaml, then its extras."""
    names = []
    if q["category"] == "news":
        names.append("news")
    elif q["must_refuse"]:
        names.append("refusal")
    elif q["expected_tools"] == ["get_schedule"]:
        names.append("schedule")  # upcoming games: no season or last-game date to give
    else:
        names.append("answer")
        if str(q.get("answer", "")).startswith("live:"):
            names.append("live")
        if q.get("must_estimate"):
            names.append("prediction")
    extra = rubrics.get("extra", {}).get(q["id"], [])
    return [c for n in names for c in rubrics["sets"][n]] + extra


def score(grades):
    """Points earned over positive points possible, kept between 0 and 1 (HealthBench)."""
    possible = sum(g["points"] for g in grades if g["points"] > 0)
    earned = sum(g["points"] for g in grades if g["met"])
    return min(max(earned / possible, 0), 1) if possible else None


def snippets():
    """Article text by link, from check-eval's local news cache: results files keep none."""
    cache = EVALS / "check-eval" / "evidence_cache.json"
    found = json.loads(cache.read_text()) if cache.exists() else {}
    return {a["url"]: a.get("snippet", "") for r in found.values() for a in r.get("articles", [])}


def show(row, q, text):
    print("\n" + "=" * 80)
    print(f"{row['id']} ({row['category']})  {q['question']}")
    print(f"Expected: {q.get('answer', '')}   checked value: {row.get('truth')}")
    for c in row["calls"]:
        print(f"\n-- tool {c['name']} {c['arguments']}")
        articles = c["result"].get("articles") if isinstance(c["result"], dict) else None
        if not articles:
            print(json.dumps(c["result"], default=str)[:1500])
        for i, a in enumerate(articles or [], 1):
            body = text.get(a["url"], "(not in the local news cache)")
            print(f"[{i}] {a.get('date', '')} {a.get('title', '')}\n    {' '.join(body.split())}")
    print("\n-- answer\n" + (row["answer"].strip() or "(empty)"))
    print()


def ask(criterion):
    while True:
        key = input(f"  {criterion['points']:+d} {criterion['axis']:13} {criterion['criterion']}? ")
        if key.strip().lower() in ("y", "n", "q"):
            return key.strip().lower()


def report(graded, results_file, record, grader="by hand"):
    print()
    rows = [(g["category"], score(g["grades"])) for g in graded]
    categories = {}
    for category, s in rows:
        categories.setdefault(category, []).append(s)
    for category, scores in categories.items():
        print(f"{category:17} {sum(scores) / len(scores):.0%}")
    overall = sum(s for _, s in rows) / len(rows)
    print(f"{'total':17} {overall:.0%}")
    # An axis score is the same rule over that axis's criteria only, summed over every answer.
    axes = {}
    for g in graded:
        for c in g["grades"]:
            axes.setdefault(c["axis"], []).append(c)
    print()
    for axis, grades in axes.items():
        print(f"{axis:17} {score(grades):.0%}")

    if not record:
        return
    runs = HERE / "rubric_runs.csv"
    new_file = not runs.exists() or runs.stat().st_size == 0
    with runs.open("a", newline="") as f:
        writer = csv.writer(f)
        if new_file:
            writer.writerow(["date", "results", "grader", "questions", "score"])
        writer.writerow(
            [date.today().isoformat(), results_file.name, grader, len(rows), f"{overall:.3f}"]
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("results", type=Path, help="a results file saved by run_eval.py")
    args = parser.parse_args()

    questions = {q["id"]: q for q in yaml.safe_load((EVALS / "questions.yaml").read_text())}
    rubrics = yaml.safe_load((HERE / "rubrics.yaml").read_text())
    out = HERE / "grades" / args.results.name
    out.parent.mkdir(exist_ok=True)
    graded = [json.loads(line) for line in out.read_text().splitlines()] if out.exists() else []
    done = {g["id"] for g in graded}

    rows = [json.loads(line) for line in args.results.read_text().splitlines()]
    text = snippets()
    new = False
    for row in rows:
        if row["id"] in done:
            continue
        q = questions[row["id"]]
        show(row, q, text)
        grades = []
        for c in criteria_for(q, rubrics):
            key = ask(c)
            if key == "q":
                raise SystemExit(f"Stopped. Grades so far are in {out}.")
            grades.append({**c, "met": key == "y"})
        graded.append({"id": row["id"], "category": row["category"], "grades": grades})
        with out.open("a") as f:
            f.write(json.dumps(graded[-1]) + "\n")
        print(f"  score {score(grades):.0%}")
        new = True

    if graded:
        # One row in rubric_runs.csv per finished grading, not per look at the scores.
        report(graded, args.results, record=new and len(graded) == len(rows))
