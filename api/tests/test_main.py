"""Checks the API routes with a fake model. Run from api/ with: python -m tests.test_main"""

import os

import httpx
import litellm
from fastapi.testclient import TestClient
from openai import OpenAIError

import main

client = TestClient(main.app)
counted, given_back = [], []
main.start_question = lambda user: counted.append(user) or (7, 4)
main.give_back = given_back.append
question = {"messages": [{"role": "user", "content": "hi"}]}


def broken(messages):
    raise OpenAIError("secret detail")
    yield


assert client.get("/api/health").json() == {"status": "ok"}

site = "https://nba-ai-and-prediction-project.vercel.app"
for origin, allowed in ((site, site), ("https://evil.example", None)):
    got = client.get("/api/health", headers={"Origin": origin})
    assert got.headers.get("access-control-allow-origin") == allowed

main.answer = lambda messages: iter(["Hel", "lo"])
# No token, or one Supabase rejects, never reaches the model.
assert client.post("/chat", json=question).status_code == 401
os.environ.update(SUPABASE_URL="https://auth.example", NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY="key")
supabase_says = {"status": 401}
main.httpx.get = lambda url, headers, timeout: httpx.Response(
    supabase_says["status"], json={"id": "user-1"}, request=httpx.Request("GET", url)
)
bearer = {"Authorization": "Bearer token"}
assert client.post("/chat", json=question, headers=bearer).status_code == 401
supabase_says["status"] = 200
client.headers.update(bearer)  # signed in from here on
got = client.post("/chat", json=question)
assert (got.text, got.headers["x-questions-left"], counted) == ("Hello", "4", ["user-1"])

main.answer = broken
failed = client.post("/chat", json=question)
assert failed.status_code == 502 and "secret" not in failed.text
assert given_back == [7]  # a failed question does not count


def limited(period):
    raise litellm.RateLimitError(f"secret: limit reached on requests per {period}", "groq", "x")
    yield


# The page shows this text, so a visitor knows it is a limit and when to come back.
for period, text in (
    ("day (RPD)", "Courtside is out of questions for today. Come back tomorrow!"),
    ("minute (RPM)", "Courtside is busy right now. Try again in a minute!"),
):
    main.answer = lambda messages, period=period: limited(period)
    got = client.post("/chat", json=question)
    assert (got.status_code, got.json()["detail"]) == (429, text), got.text

for bad in ([], [{"role": "system", "content": "x"}], [{"role": "user", "content": ""}]):
    assert client.post("/chat", json={"messages": bad}).status_code == 422


def over(user):
    raise main.LimitReached("You have used today's 5 questions. Come back tomorrow!", 0)


main.answer = lambda messages: iter(["never"])
main.start_question = over
got = client.post("/chat", json=question)
assert (got.status_code, got.headers["x-questions-left"]) == (429, "0")
assert got.json()["detail"].startswith("You have used today's 5")


def database_down(user):
    raise OSError("secret")


main.start_question = database_down  # no count means no answer
got = client.post("/chat", json=question)
assert got.status_code == 503 and "secret" not in got.text

print("ok")
