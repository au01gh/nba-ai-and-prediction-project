"""Checks the API routes with a fake model. Run from api/ with: python -m tests.test_main"""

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
assert client.post("/chat", json=question).text == "Hello"

main.answer = broken
failed = client.post("/chat", json=question)
assert failed.status_code == 502 and "secret" not in failed.text

for bad in ([], [{"role": "system", "content": "x"}], [{"role": "user", "content": ""}]):
    assert client.post("/chat", json={"messages": bad}).status_code == 422

print("ok")
