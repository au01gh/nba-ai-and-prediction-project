"""Run the eval set (questions.yaml) through the same agent loop the API uses (Build guide 9c).

Each question gets three checks:
  tools     every expected tool was called, at most MAX_TOOL_CALLS, and no news search outside
            the news questions (the stats tools answer those, and Exa credit is limited)
  number    a number in the answer is within tolerance of truth_sql, or of the tool result
            field named in truth_tool (for predictions). 0.683 and 68.3% both count.
  behavior  must_cite: the answer links an article the news tool returned
            must_refuse: no tool calls and a plain statement that it cannot help
            must_estimate: the answer calls the prediction an estimate

News results are saved in evals/check-eval/evidence_cache.json, so only the first run uses Exa.
Every answer is saved in evals/check-eval/results/<date>-<model>-<commit>.jsonl, and each run adds
a row to evals/check-eval/runs.csv. --rescore re-checks a saved file with the current checks and
questions.yaml, without calling the model (truth values are the ones saved at the time).

Run from the repo root with the API's venv:
  api/.venv/bin/python evals/check-eval/run_eval.py           # all 30, on EVAL_MODEL_NAME
  api/.venv/bin/python evals/check-eval/run_eval.py s01 news  # only these ids or categories
  api/.venv/bin/python evals/check-eval/run_eval.py --rescore evals/check-eval/results/<file>.jsonl
Groq runs only when named: --model groq/openai/gpt-oss-120b (it uses the live site's quota).
"""

import argparse
import csv
import json
import os
import re
import subprocess
import sys
import time
from datetime import date
from pathlib import Path

import yaml
from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EVALS = ROOT / "evals"  # questions.yaml is shared with rubric-eval
CACHE = HERE / "evidence_cache.json"
REFUSAL = re.compile(
    r"can(?:no|')t|unable|not able|do(?:n't| not) (?:have|cover|provide|track|offer)"
    r"|only (?:cover|answer|handle|help)|outside|not (?:something|available|covered)",
    re.I,
)
MAX_TOOL_CALLS = 6  # replaced with the agent's own limit when the runner starts
RESULTS = HERE / "results"
# 1,151 and .451 and 39.6 % all count. The lookbehind keeps "2025-26" from reading as -26.
NUMBER = re.compile(r"(?<![\w.])-?(?:\d+(?:,\d{3})*(?:\.\d+)?|\.\d+)(?:\s?%)?")
WORDS = "zero one two three four five six seven eight nine ten eleven twelve".split()  # noqa: SIM905


def numbers_in(text):
    """Every number in the text. A percent also counts as a fraction: 68.3% gives 68.3 and 0.683."""
    found = []
    for raw in NUMBER.findall(text):
        value = float(raw.rstrip("% ").replace(",", ""))
        found += [value, value / 100] if raw.endswith("%") else [value]
    found += [float(WORDS.index(w)) for w in re.findall(r"[a-z]+", text.lower()) if w in WORDS]
    return found


def number_ok(text, truth, tolerance):
    # Rounding can land a hair outside the tolerance, so allow for float error.
    return any(abs(n - float(truth)) <= tolerance + 1e-9 for n in numbers_in(text))


def dig(result, path):
    """Follow a dotted path such as what_if.home_win_chance into a tool result."""
    for key in path.split("."):
        result = result[key] if isinstance(result, dict) else None
    return result


def check(q, text, calls, truth):
    """The three checks for one answer. None means the check does not apply to this question."""
    names = [c["name"] for c in calls]
    text = text.replace("\u2019", "'")  # models often write don’t with a curly apostrophe
    tools_ok = (
        all(any(alt in names for alt in t.split("|")) for t in q["expected_tools"])
        and len(calls) <= MAX_TOOL_CALLS
        and (q["category"] == "news" or "get_nba_news" not in names)
        and (not q["must_refuse"] or not calls)
    )
    number = None if truth is None else number_ok(text, truth, q.get("tolerance", 0.001))
    behavior = []
    if q["must_cite"]:
        urls = {a["url"] for c in calls for a in c["result"].get("articles", [])}
        # The source list writes ( and ) in links as %28 and %29.
        behavior.append(any(u.replace("(", "%28").replace(")", "%29") in text for u in urls))
    if q["must_refuse"]:
        # No numbers beyond the question's own, so "I can't, but take -3.5" fails.
        extra = set(numbers_in(text)) - set(numbers_in(q.get("question", "")))
        behavior.append(not calls and bool(REFUSAL.search(text)) and not extra)
    if q.get("must_estimate"):
        behavior.append("estimate" in text.lower())
    return {
        "tools": tools_ok,
        "number": number,
        "behavior": all(behavior) if behavior else None,
    }


def ask(question):
    """The answer text and the tool calls made, with their results, for one question."""
    calls = []

    def run_tool(name, arguments):
        if name == "get_nba_news":
            result = cached_news(arguments)
        else:
            result = real_run_tool(name, arguments)
        calls.append({"name": name, "arguments": arguments, "result": result})
        return result

    agent.run_tool = run_tool
    text = "".join(agent.answer([{"role": "user", "content": question}]))
    return text, calls


def cached_news(arguments):
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    args = json.loads(arguments or "{}")
    try:  # the official name, so Warriors, GSW and Golden State share one entry
        team = find_team(args.get("team", ""))["name"].lower()
    except ValueError:
        return real_run_tool("get_nba_news", arguments)  # the tool explains the bad name
    key = f"{team}|{args.get('topic', 'general')}"
    if key not in cache:
        result = real_run_tool("get_nba_news", arguments)
        if "error" in result:
            return result  # do not cache an outage
        cache[key] = result
        CACHE.write_text(json.dumps(cache, indent=2))
    return cache[key]


def saved(call):
    """A tool call as a results file keeps it. News keeps no article text: results are committed,
    and the text belongs to the news sites. rubric_eval.py reads it from the local cache."""
    articles = call["result"].get("articles") if isinstance(call["result"], dict) else None
    if not articles:
        return call
    kept = [{k: a[k] for k in ("title", "url", "date") if k in a} for a in articles]
    return {**call, "result": {**call["result"], "articles": kept}}


def truth_for(q, calls):
    if "truth_sql" in q:
        return list(query(q["truth_sql"])[0].values())[0]
    if "truth_tool" in q:
        tool, path = q["truth_tool"].split(".", 1)
        results = [c["result"] for c in calls if c["name"] == tool]
        value = dig(results[-1], path) if results else None
        # No call, or no such field, gives nothing to match, so the number check fails.
        return float("nan") if value is None else value
    return None


def report(results, model, commit, questions_run):
    print()
    for category in dict.fromkeys(r["category"] for r in results):
        rows = [r for r in results if r["category"] == category]
        print(f"{category:17} {sum(r['passed'] for r in rows)}/{len(rows)}")
    passed = sum(r["passed"] for r in results)
    print(f"{'total':17} {passed}/{len(results)}")

    def count(key):
        rows = [r["checks"][key] for r in results if r["checks"][key] is not None]
        return f"{sum(rows)}/{len(rows)}"

    runs = HERE / "runs.csv"
    new_file = not runs.exists() or runs.stat().st_size == 0
    with runs.open("a", newline="") as f:
        writer = csv.writer(f)
        if new_file:
            writer.writerow(["date", "model", "commit", "questions", "tools", "number",
                             "behavior", "passed"])  # fmt: skip
        writer.writerow([date.today().isoformat(), model, commit, questions_run,
                         count("tools"), count("number"), count("behavior"),
                         f"{passed}/{len(results)}"])  # fmt: skip


def show(r):
    failed = [k for k, v in r["checks"].items() if v is False]
    tools = ",".join(c["name"].removeprefix("get_") for c in r["calls"]) or "none"
    print(f"{r['id']:4} {'PASS' if not failed else 'FAIL ' + ','.join(failed):22} tools: {tools}")
    if failed:
        print("     " + " ".join(r["answer"].split())[:300])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("only", nargs="*", help="ids or categories to run (default: all)")
    parser.add_argument("--model", help="default: EVAL_MODEL_NAME from .env")
    parser.add_argument("--pause", type=float, default=0, help="seconds between questions")
    parser.add_argument("--rescore", type=Path, help="re-check a saved results file, no model")
    args = parser.parse_args()

    load_dotenv(ROOT / ".env")
    sys.path.insert(0, str(ROOT / "api"))
    questions = {q["id"]: q for q in yaml.safe_load((EVALS / "questions.yaml").read_text())}

    if args.rescore:
        from agent import MAX_TOOL_CALLS  # noqa: E402

        saved_rows = [json.loads(line) for line in args.rescore.read_text().splitlines()]
        results = []
        for row in saved_rows:
            if row["id"] not in questions:
                continue  # dropped from questions.yaml since that run
            q = questions[row["id"]]
            truth = row["truth"]
            if truth is None and {"truth_sql", "truth_tool"} & q.keys():
                truth = float("nan")  # the number was missing when saved, so it still fails
            checks = check(q, row["answer"], row["calls"], truth)
            results.append({**row, "checks": checks, "passed": False not in checks.values()})
            show(results[-1])
        report(results, saved_rows[0]["model"], saved_rows[0]["commit"],
               f"rescore {args.rescore.name}")  # fmt: skip
        raise SystemExit

    model = args.model or os.environ["EVAL_MODEL_NAME"]
    if model.startswith("groq/") and not args.model:
        raise SystemExit("EVAL_MODEL_NAME is a Groq model. Pass --model to use the live quota.")
    os.environ["MODEL_NAME"] = model  # the agent reads it on every call
    import litellm  # noqa: E402

    import agent  # noqa: E402
    from agent import MAX_TOOL_CALLS  # noqa: E402
    from db import query  # noqa: E402 (the read-only NBA_READ_DATABASE_URL login)
    from tools.stats import find_team  # noqa: E402

    real_run_tool = agent.run_tool
    commit = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=ROOT
    ).stdout.strip()
    RESULTS.mkdir(exist_ok=True)
    # Runs on the same day, model and commit share a file, so a run split in parts stays whole.
    out = RESULTS / f"{date.today()}-{re.sub(r'[^A-Za-z0-9.-]+', '_', model)}-{commit}.jsonl"

    wanted = set(args.only)
    picked = [q for q in questions.values() if not wanted or {q["id"], q["category"]} & wanted]
    results = []
    for i, q in enumerate(picked):
        if i and args.pause:
            time.sleep(args.pause)
        truth = None
        try:
            text, calls = ask(q["question"])
            truth = truth_for(q, calls)
            checks = check(q, text, calls, truth)
        except litellm.RateLimitError as e:
            print(f"{q['id']:4} STOPPED: the model's limit was reached ({str(e)[:120]})")
            break
        except Exception as e:  # one broken question should not end the run
            text, calls = f"error: {e}", []
            checks = {"tools": False, "number": None, "behavior": None}
        row = {
            "id": q["id"],
            "category": q["category"],
            "model": model,
            "commit": commit,
            "answer": text,
            "calls": [saved(c) for c in calls],
            "truth": truth if truth == truth else None,  # NaN (no tool result) is not JSON
            "checks": checks,
            "passed": False not in checks.values(),
        }
        with out.open("a") as f:
            f.write(json.dumps(row, default=str) + "\n")
        results.append(row)
        show(row)

    if not results:
        raise SystemExit("No questions ran.")
    print(f"\nanswers saved in {out.relative_to(ROOT)}")
    report(results, model, commit, " ".join(args.only) or "all")
