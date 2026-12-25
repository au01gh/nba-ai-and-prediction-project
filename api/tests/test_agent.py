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
assert list(agent.answer([{"role": "user", "content": "hi"}])) == ["Warriors are", " 14-13."]
assert calls[-1]["role"] == "tool" and calls[-1]["content"] == '{"wins": 1}', calls


def always_wants_news(**kwargs):
    calls.append(kwargs["messages"][-1])
    function = NS(name="get_nba_news", arguments="{}")
    return iter([chunk(tool_calls=[NS(index=0, id=f"call{len(calls)}", function=function)])])


# News searches cost money, so they stop at their own lower limit.
calls.clear()
searched = []
agent.TOOLS["get_nba_news"] = lambda **kwargs: searched.append(1) or {"articles": []}
agent.litellm.completion = always_wants_news
"".join(agent.answer([{"role": "user", "content": "hi"}]))
assert len(searched) == agent.MAX_NEWS_SEARCHES, searched
assert "News search limit" in calls[-1]["content"], calls[-1]


def cites_news(**kwargs):
    calls.append(kwargs["messages"][-1])
    if len(calls) == 1:
        function = NS(name="get_nba_news", arguments="{}")
        return iter([chunk(tool_calls=[NS(index=0, id="call1", function=function)])])
    return iter(
        [
            chunk("Curry is out 【"),
            chunk("2†L1"),
            chunk("】. Moody too [1, 2]. No [9]."),
            chunk(" [x"),
        ]
    )


# Citations are numbered in order, even in odd brackets or split over pieces, with one list below.
calls.clear()
agent.TOOLS["get_nba_news"] = lambda **kwargs: {
    "articles": [
        {
            "title": "Out [x](http://evil.com) *",
            "url": "https://a.com/1",
            "date": "2026-12-18",
            "snippet": "",
        },
        {"title": "Moody", "url": "https://www.b.com/(2)", "date": "2026-12-19", "snippet": ""},
    ]
}
agent.litellm.completion = cites_news
reply = "".join(agent.answer([{"role": "user", "content": "hi"}]))
a = r"[Out \[x\](http://evil.com) \*](https://a.com/1)" + "  \n   a.com, 2026-12-18"
b = "[Moody](https://www.b.com/%282%29)  \n   b.com, 2026-12-19"
head = "\n\n---\n\n**Sources**\n\n"
assert reply == f"Curry is out [1]. Moody too [2][1]. No. [x{head}1. {b}\n2. {a}", reply
assert "a.com/1" not in calls[1]["content"] and '"id": 2' in calls[1]["content"], calls[1]

# If the model forgets to cite, the sources are added at the end.
calls.clear()
agent.litellm.completion = lambda **kwargs: (
    iter([chunk("Curry is out.")]) if calls else cites_news(**kwargs)
)
reply = "".join(agent.answer([{"role": "user", "content": "hi"}]))
assert reply == f"Curry is out.{head}1. {a}\n2. {b}", reply

# Old sources and markers are not sent back, or an old [1] would link to a new article.
sent = []
agent.litellm.completion = lambda **kwargs: sent.append(kwargs["messages"]) or iter([chunk("ok")])
past = {"role": "assistant", "content": f"Curry is out [1].{head}1. {a}"}
"".join(agent.answer([{"role": "user", "content": "why [1]?"}, past]))
assert [m["content"] for m in sent[0][1:]] == ["why [1]?", "Curry is out."], sent


def talks_first(**kwargs):
    if kwargs["messages"][-1]["role"] == "tool":
        return iter([chunk("They won.")])
    return iter([chunk("Let me check."), chunk(tool_calls=[tool_call(1)])])


# Text before a tool call does not run into the answer.
agent.litellm.completion = talks_first
reply = "".join(agent.answer([{"role": "user", "content": "hi"}]))
assert reply == "Let me check.\n\nThey won.", reply

# Every tool the model can call is described to it, and its name starts with get_.
names = [tool["function"]["name"] for tool in agent.SCHEMAS]
assert sorted(names) == sorted(agent.TOOLS) and all(n.startswith("get_") for n in names), names

assert agent.run_tool("nope", "{}") == {"error": "Unknown tool nope."}
assert "error" in agent.run_tool("get_team_stats", "not json")


# One retry after a per-minute limit; a daily limit or a long wait is not retried.
def limited(text):
    tries = []

    def fake(**kwargs):
        tries.append(1)
        if len(tries) == 1:
            raise agent.litellm.RateLimitError(text, "groq", "x")
        return iter([chunk("ok")])

    return fake, tries


agent.time.sleep = lambda seconds: None
agent.os.environ.pop("FALLBACK_MODEL_NAME", None)
for text, retried in (
    ("Rate limit on tokens per minute (TPM). Please try again in 7.5s.", True),
    ("Rate limit on requests per day (RPD). Please try again in 1m2.3s.", False),
    ("Rate limit on tokens per minute (TPM). Please try again in 1m2.3s.", False),
):
    agent.litellm.completion, tries = limited(text)
    try:
        assert "".join(agent.answer([{"role": "user", "content": "hi"}])) == "ok" and retried, text
    except agent.litellm.RateLimitError:
        assert not retried, text
    assert len(tries) == (2 if retried else 1), text

# With a fallback model, a daily limit, or a per-minute limit that outlasts the retry, uses it.
agent.os.environ["FALLBACK_MODEL_NAME"] = "cloudflare/backup"
for text, groq_tries in (
    ("Rate limit on requests per day (RPD). Please try again in 1m2.3s.", 1),
    ("Rate limit on tokens per minute (TPM). Please try again in 7.5s.", 2),
):
    models = []

    def groq_out(models=models, text=text, **kwargs):
        models.append(kwargs["model"])
        if kwargs["model"] != "cloudflare/backup":
            raise agent.litellm.RateLimitError(text, "groq", "x")
        return iter([chunk("ok")])

    agent.litellm.completion = groq_out
    assert "".join(agent.answer([{"role": "user", "content": "hi"}])) == "ok", text
    assert models == [agent.os.environ["MODEL_NAME"]] * groq_tries + ["cloudflare/backup"], models
del agent.os.environ["FALLBACK_MODEL_NAME"]

print("ok")
