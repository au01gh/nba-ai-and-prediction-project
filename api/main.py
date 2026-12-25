import logging
import os
from itertools import chain
from typing import Annotated, Literal

import httpx
import litellm
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from agent import answer
from limits import LimitReached, give_back, start_question

# Langfuse records each model call with its messages, tool calls and token counts (Step 8d).
if os.environ.get("LANGFUSE_PUBLIC_KEY"):
    litellm.success_callback = ["langfuse"]
    litellm.failure_callback = ["langfuse"]

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "https://nba-ai-and-prediction-project.vercel.app"],
    allow_methods=["POST"],
    allow_headers=["Content-Type", "Authorization"],
    expose_headers=["X-Questions-Left"],
)


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=20_000)


class ChatRequest(BaseModel):
    messages: Annotated[list[Message], Field(min_length=1, max_length=50)]


@app.get("/api/health")
def health():
    return {"status": "ok"}


def signed_in(authorization: Annotated[str | None, Header()] = None) -> str:
    """The visitor's Supabase user id. Supabase checks the token, so a made-up or expired one fails.
    The page signs visitors in invisibly, after a Cloudflare Turnstile bot check."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Reload the page to start a new session.")
    try:
        res = httpx.get(
            f"{os.environ['SUPABASE_URL']}/auth/v1/user",
            headers={
                "Authorization": authorization,
                "apikey": os.environ["NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY"],
            },
            timeout=5,
        )
    except httpx.HTTPError:
        logging.exception("sign-in check failed")
        raise HTTPException(503, "Sign-in is unavailable. Try again in a minute.") from None
    if res.status_code != 200:
        raise HTTPException(401, "Your session ended. Reload the page.")
    return res.json()["id"]


@app.post("/chat")
def chat(body: ChatRequest, user: Annotated[str, Depends(signed_in)]):
    try:
        row, left = start_question(user)
    except LimitReached as e:
        raise HTTPException(429, str(e), headers={"X-Questions-Left": str(e.left)}) from None
    except Exception:  # no count, no answer: the caps must hold even when the database is down
        logging.exception("question count failed")
        raise HTTPException(503, "Courtside is busy right now. Try again in a minute.") from None
    reply = answer([m.model_dump() for m in body.messages])
    try:
        # Wait for the first chunk so a failed model call returns an error, not an empty 200.
        first = next(reply, "")
    except litellm.RateLimitError as e:
        give_back(row)
        logging.exception("model limit reached")
        # Groq says which limit it was: "requests per day (RPD)" or "tokens per minute (TPM)".
        if "per day" in str(e):
            text = "Courtside is out of questions for today. Come back tomorrow!"
        else:
            text = "Courtside is busy right now. Try again in a minute!"
        raise HTTPException(429, text) from None
    except (
        Exception
    ):  # LiteLLM does not raise one error type, so treat any failure here as the model's
        give_back(row)
        logging.exception("model call failed")
        raise HTTPException(502, "The model is unavailable. Try again in a minute.") from None
    return StreamingResponse(
        chain([first], reply), media_type="text/plain", headers={"X-Questions-Left": str(left)}
    )
