"""Checks the agent loop with a fake model. Run from api/ with: python -m tests.test_agent"""

import json
from types import SimpleNamespace as NS

import agent

calls = []


def tool_call(i):
    function = NS(name="get_team_stats", arguments=json.dumps({"team": "Warriors"}))
    return NS(id=f"call{i}", function=function)


def always_wants_tools(**kwargs):
    """A model that keeps asking for tools, even when told not to."""
    calls.append(kwargs["tool_choice"])
    message = NS(content="", tool_calls=[tool_call(len(calls))])
    return NS(choices=[NS(message=message)])


agent.litellm.completion = always_wants_tools
agent.TOOLS["get_team_stats"] = lambda **kwargs: {"wins": 1}

reply = "".join(agent.answer([{"role": "user", "content": "hi"}]))
assert reply.startswith("Sorry"), reply
assert len(calls) == agent.MAX_TOOL_CALLS + 1 and calls[-1] == "none", calls

assert agent.run_tool("nope", "{}") == {"error": "Unknown tool nope."}
assert "error" in agent.run_tool("get_team_stats", "not json")
print("ok")
