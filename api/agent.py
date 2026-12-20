import json
import logging
import os
from datetime import date

import litellm
import psycopg
from dotenv import load_dotenv

from tools.stats import TOOL as STATS_TOOL
from tools.stats import get_team_stats

load_dotenv()

MAX_TOOL_CALLS = 6
TOOLS = {"get_team_stats": get_team_stats}
SCHEMAS = [STATS_TOOL]

PROMPT = """You are Courtside, an NBA assistant for team-level questions.
Today is {today}. The database holds regular season games from 2010-11 to now. It has no playoffs.
Use get_team_stats for records, win percentage, points scored and allowed, and splits.
Every number you state must come from a tool result in this conversation.
If no tool gives it, say you do not have it.
Say which season and filters each number covers,
and the date of the last game counted for the current season.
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
        response = litellm.completion(
            model=os.environ["MODEL_NAME"],
            messages=messages,
            tools=SCHEMAS,
            tool_choice="auto" if calls < MAX_TOOL_CALLS else "none",
            timeout=60,
        )
        reply = response.choices[0].message
        if not reply.tool_calls:
            # shortcut: the answer arrives in one piece, stream the last call if waiting feels slow
            yield reply.content or ""
            return
        messages.append(
            {
                "role": "assistant",
                "content": reply.content or "",
                "tool_calls": [
                    {
                        "id": c.id,
                        "type": "function",
                        "function": {"name": c.function.name, "arguments": c.function.arguments},
                    }
                    for c in reply.tool_calls
                ],
            }
        )
        for c in reply.tool_calls:
            calls += 1
            result = (
                run_tool(c.function.name, c.function.arguments)
                if calls <= MAX_TOOL_CALLS
                else {"error": "Tool limit reached. Answer with what you have."}
            )
            messages.append({"role": "tool", "tool_call_id": c.id, "content": json.dumps(result)})
    yield "Sorry, I could not finish that answer. Try asking a simpler question."
