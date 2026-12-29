from itertools import chain
from typing import Annotated, Literal
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from agent import answer
from limits import LimitReached, give_back, start_question
import logging
import os
import httpx
import litellm

# log model calls to langfuse
if os.environ.get("LANGFUSE_PUBLIC_KEY"):
    litellm.success_callback = ["langfuse"]
    litellm.failure_callback = ["langfuse"]

MAX_CHARS = 20_000  # same as MAX_CHARS in web/app/page.tsx

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins = ["http://localhost:3000", "https://nba-ai-and-prediction-project.vercel.app"],
    allow_methods = ["POST"],
    allow_headers = ["Content-Type", "Authorization"],
    expose_headers = ["X-Questions-Left"])

class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length = 1, max_length = MAX_CHARS)

class ChatRequest(BaseModel):
    messages: Annotated[list[Message], Field(min_length = 1, max_length = 50)]

@app.get("/api/health")
def health():
    return {"status": "ok"}

# the visitor's user id, checked by supabase
def signed_in(authorization: Annotated[str | None, Header()] = None) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Couldn't start the session. Reload the page.")

    try:
        response = httpx.get(
            f"{os.environ['SUPABASE_URL']}/auth/v1/user",
            headers = {
                "Authorization": authorization,
                "apikey": os.environ["NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY"]
            },
            timeout = 5)
    except httpx.HTTPError:
        logging.exception("sign-in check failed")
        raise HTTPException(
            503, "Sign-in is unavailable right now. Try again in a minute.") from None

    if response.status_code != 200:
        raise HTTPException(401, "Your session ended. Reload the page.")

    return response.json()["id"]

@app.post("/chat")
def chat(body: ChatRequest, user_id: Annotated[str, Depends(signed_in)]):
    try:
        row_id, questions_left = start_question(user_id)
    except LimitReached as e:
        headers = {"X-Questions-Left": str(e.questions_left)}
        raise HTTPException(429, str(e), headers = headers) from None
    except Exception:  # no count means no answer
        logging.exception("question count failed")
        raise HTTPException(503, "Courtside is busy right now. Try again in a minute.") from None

    reply = answer([m.model_dump() for m in body.messages])

    try:
        # wait for the first chunk so a failed call returns an error
        first = next(reply, "")
    except litellm.RateLimitError as e:
        give_back(row_id)
        logging.exception("model limit reached")

        # daily limit or per-minute limit
        if "per day" in str(e):
            text = "Courtside is out of questions for today. Come back tomorrow."
        else:
            text = "Courtside is busy right now. Try again in a minute."

        raise HTTPException(429, text) from None
    except Exception:  # litellm has no single error type
        give_back(row_id)
        logging.exception("model call failed")
        raise HTTPException(
            502, "The model is unavailable right now. Try again in a minute.") from None

    return StreamingResponse(
        chain([first], reply),
        media_type = "text/plain",
        headers = {"X-Questions-Left": str(questions_left)})
