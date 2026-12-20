"""Checks the agent loop with a fake model. Run from api/ with: python -m tests.test_agent"""

import json
from types import SimpleNamespace as NS

import agent

calls = []


def tool_call(i):
    function = NS(name="get_team_stats", arguments=json.dumps({"team": "Warriors"}))
    return NS(index=0, id=f"call{i}", function=function)


def chunk(content=None, tool_calls=None):
    return NS(choices=[NS(delta=NS(content=content, tool_calls=tool_calls))])


def always_wants_tools(**kwargs):
    """A model that keeps asking for tools, even when told not to, split over two chunks."""
    calls.append(kwargs["tool_choice"])
    i = len(calls)
    first = NS(index=0, id=f"call{i}", function=NS(name="get_team_stats", arguments='{"team": '))
    rest = NS(index=0, id=None, function=NS(name=None, arguments='"Warriors"}'))
    return iter([NS(choices=[]), chunk(tool_calls=[first]), chunk(tool_calls=[rest])])


def answers_after_one_tool(**kwargs):
    calls.append(kwargs["messages"][-1])
    if len(calls) == 1:
        return iter([chunk(tool_calls=[tool_call(1)])])
    return iter([chunk("Warriors are "), chunk("14-13.")])


seen = []
agent.TOOLS["get_team_stats"] = lambda **kwargs: seen.append(kwargs) or {"wins": 1}

# The loop ends even if the model never stops asking for tools.
agent.litellm.completion = always_wants_tools
reply = "".join(agent.answer([{"role": "user", "content": "hi"}]))
assert reply.startswith("Sorry"), reply
assert len(calls) == agent.MAX_TOOL_CALLS + 1 and calls[-1] == "none", calls
assert seen[0] == {"team": "Warriors"}, seen  # tool call pieces were joined

# A normal question: one tool call, then the answer streams in pieces.
calls.clear()
agent.litellm.completion = answers_after_one_tool
assert list(agent.answer([{"role": "user", "content": "hi"}])) == ["Warriors are ", "14-13."]
assert calls[-1]["role"] == "tool" and calls[-1]["content"] == '{"wins": 1}', calls

assert agent.run_tool("nope", "{}") == {"error": "Unknown tool nope."}
assert "error" in agent.run_tool("get_team_stats", "not json")
print("ok")
