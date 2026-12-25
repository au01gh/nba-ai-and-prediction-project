"""Checks the API routes with a fake model. Run from api/ with: python -m tests.test_main"""

import os

import httpx
import litellm
from fastapi.testclient import TestClient
from openai import OpenAIError

import main

client = TestClient(main.app)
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
os.environ.update(SUPABASE_URL="https://auth.example", SUPABASE_ANON_KEY="key")
supabase_says = {"status": 401}
main.httpx.get = lambda url, headers, timeout: httpx.Response(
    supabase_says["status"], json={"id": "user-1"}, request=httpx.Request("GET", url)
)
bearer = {"Authorization": "Bearer token"}
assert client.post("/chat", json=question, headers=bearer).status_code == 401
supabase_says["status"] = 200
client.headers.update(bearer)  # signed in from here on
assert client.post("/chat", json=question).text == "Hello"

main.answer = broken
failed = client.post("/chat", json=question)
assert failed.status_code == 502 and "secret" not in failed.text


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

print("ok")
