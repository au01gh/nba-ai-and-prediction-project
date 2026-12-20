import json
import logging
import os
from datetime import date

import litellm
import psycopg
from dotenv import load_dotenv

from tools.calc import TOOL as CALC_TOOL
from tools.calc import calculate
from tools.stats import COMPARE_TOOL, compare_teams, get_team_stats
from tools.stats import TOOL as STATS_TOOL

load_dotenv()

MAX_TOOL_CALLS = 6
TOOLS = {"get_team_stats": get_team_stats, "compare_teams": compare_teams, "calculate": calculate}
SCHEMAS = [STATS_TOOL, COMPARE_TOOL, CALC_TOOL]

PROMPT = """You are Courtside, an NBA assistant for team-level questions.
Today is {today}. The database holds regular season games from 2010-11 to now. It has no playoffs.
Use get_team_stats for one team and compare_teams whenever two teams are compared.
Every number you state must appear in a tool result in this conversation.
Never do arithmetic yourself.
For a number no tool gives, use calculate on numbers from tool results.
If a tool result does not have it, leave it out or say you do not have it.
Say which season and filters each number covers,
and the date of the last game counted for the current season.
Write for a fan: do not name tools or their settings, and add no sources list or markers like 【1】.
You do not cover players, injuries, news or predictions yet. Say so in one sentence if asked."""


def run_tool(name, arguments):
    if name not in TOOLS:
        return {"error": f"Unknown tool {name}."}
    try:
        return TOOLS[name](**json.loads(arguments or "{}"))
    # Bad arguments from the model go back to it so it can fix them.
    except (TypeError, ValueError) as e:
        return {"error": str(e)}
    except psycopg.Error:
        logging.exception("tool %s failed", name)
        return {"error": "The database is unavailable right now."}


def answer(messages):
    """Yield the reply. Runs the tools the model asks for, at most MAX_TOOL_CALLS per question."""
    messages = [
        {"role": "system", "content": PROMPT.format(today=date.today().isoformat())},
        *messages,
    ]
    calls = 0
    # Each round makes at least one tool call, and once the limit is hit tools are switched off.
    for _ in range(MAX_TOOL_CALLS + 1):
        stream = litellm.completion(
            model=os.environ["MODEL_NAME"],
            messages=messages,
            tools=SCHEMAS,
            tool_choice="auto" if calls < MAX_TOOL_CALLS else "none",
            timeout=60,
            stream=True,
        )
        text, wanted = "", {}
        for chunk in stream:
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            if delta.content:
                text += delta.content
                yield delta.content
            for piece in delta.tool_calls or []:
                call = wanted.setdefault(piece.index, {"id": "", "name": "", "arguments": ""})
                call["id"] = piece.id or call["id"]
                call["name"] += piece.function.name or ""
                call["arguments"] += piece.function.arguments or ""
        if not wanted:
            return
        messages.append(
            {
                "role": "assistant",
                "content": text,
                "tool_calls": [
                    {
                        "id": c["id"],
                        "type": "function",
                        "function": {"name": c["name"], "arguments": c["arguments"]},
                    }
                    for c in wanted.values()
                ],
            }
        )
        for c in wanted.values():
            calls += 1
            result = (
                run_tool(c["name"], c["arguments"])
                if calls <= MAX_TOOL_CALLS
                else {"error": "Tool limit reached. Answer with what you have."}
            )
            messages.append(
                {"role": "tool", "tool_call_id": c["id"], "content": json.dumps(result)}
            )
    yield "Sorry, I could not finish that answer. Try asking a simpler question."
