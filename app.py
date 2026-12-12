import logging
import re
from pathlib import Path
from typing import Annotated
import threading
import time
from collections import deque

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, StringConstraints

from query import answer, NOT_FOUND

log = logging.getLogger("tax-assistant")
app = FastAPI(title="Pakistan Taxpayer Assistant")

INDEX_HTML = Path(__file__).parent / "static" / "index.html"



PER_MINUTE = 10
PER_DAY = 300

_recent = deque()
_lock = threading.Lock()

# 13 digits, with or without dashes: 12345-1234567-1 or 1234512345671
CNIC_RE = re.compile(r"\b\d{5}-?\d{7}-?\d\b")
CNIC_REPLY = (
    "For your privacy, I don't process CNIC numbers, and this question was not sent anywhere. "
    "To check if you are on the Active Taxpayers List, use FBR's online ATL portal, "
    "or send 'ATL <13-digit CNIC>' by SMS to 9966."
)


class AskRequest(BaseModel):
    # strips spaces first, then checks the length -> FastAPI returns 422 automatically if it fails
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]


class AskResponse(BaseModel):
    answer: str
    sources: list
    refused: bool


@app.get("/")
def home():
    return FileResponse(INDEX_HTML)

def allow_request() -> bool:
    now = time.time()
    with _lock:

        while _recent and now - _recent[0] > 86400:     # 86,400 s = 24 hours
               _recent.popleft()                            # drop old times from the left
        if len(_recent) >= PER_DAY:
               return False
        last_minute = sum(1 for t in _recent if now - t < 60)
        if last_minute >= PER_MINUTE:
               return False
        _recent.append(now)
        return True

@app.post("/api/ask", response_model=AskResponse)
def ask(req: AskRequest):          # plain "def", not "async def" -- see note 1
    question = req.question


    if CNIC_RE.search(question):
            return {"answer": CNIC_REPLY, "sources": [], "refused": False}
    if not allow_request():
        raise HTTPException(status_code=429,
                            detail="Too many questions right now. Please try again in a minute.")
    try:
            out = answer(question)
    except Exception as e:
            log.warning("answer() failed: %s", type(e).__name__)     # error TYPE only, never the question
            raise HTTPException(status_code=503,
                                detail="The service is busy right now. Please try again in a minute.")
    #
    refused = NOT_FOUND in out["answer"]

    return {"answer": out["answer"],
                "sources": [] if refused else out["sources"],
                "refused": refused}
