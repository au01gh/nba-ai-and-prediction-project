"""Checks search_nba_news with a fake Exa. Run from api/ with: python -m tests.test_news"""

import json
from datetime import date, timedelta
from types import SimpleNamespace as NS

import agent
from tools import news

news.find_team = lambda team: {"name": "Golden State Warriors"}
sent = []


def fake_exa(results=(), error=None):
    def search(query, **kwargs):
        sent.append({"query": query, **kwargs})
        if error:
            raise error
        return NS(results=results)

    news.Exa = lambda **kwargs: NS(search=search)


# Long articles are cut to about 1,500 tokens (4 characters each), and missing fields are fine.
long = NS(
    title="t" * 500,
    url="https://example.com/" + "u" * 100,
    published_date="2026-12-19T00:00:59.000Z",
    highlights=["a" * 2000, "b" * 2000],
)
empty = NS(title=None, url="https://example.com", published_date=None, highlights=None)
fake_exa([long] * 4 + [empty])
result = news.search_nba_news("Warriors", "injuries")
assert len(json.dumps(result)) < 6000, len(json.dumps(result))
assert result["articles"][0]["date"] == "2026-12-19", result
assert result["articles"][4] == {
    "title": "",
    "url": "https://example.com",
    "date": "",
    "snippet": "",
}
assert sent[0]["query"] == "Golden State Warriors NBA news injuries", sent
assert sent[0]["start_published_date"] == (date.today() - timedelta(days=14)).isoformat(), sent

news.search_nba_news("Warriors", "general")
assert sent[1]["query"] == "Golden State Warriors NBA news", sent

# Out of credit or down: the model is told, without the details, and the answer goes on.
for error in (ValueError("status code 402: secret detail"), ConnectionError("secret detail")):
    fake_exa(error=error)
    failed = agent.run_tool("search_nba_news", '{"team": "Warriors", "topic": "general"}')
    assert failed == {"error": "News search is unavailable right now."}, failed
print("ok")
