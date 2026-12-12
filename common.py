import math
import os
import random
import time

import psycopg
import requests
from dotenv import load_dotenv

load_dotenv()
API_KEY = os.environ["GEMINI_API_KEY"]
DATABASE_URL = os.environ["DATABASE_URL"]

BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"
EMBED_MODEL = "gemini-embedding-001"
CHAT_MODEL = "gemini-3.5-flash-lite"


def normalize(v: list) -> list:
    length = math.sqrt(sum(x * x for x in v))
    if length == 0:
        return v
    return [x / length for x in v]


def to_vector_literal(vec: list) -> str:
    return "[" + ",".join(str(x) for x in vec) + "]"


def post_with_retry(url: str, body: dict) -> dict:
    """POST to Gemini. Retry 429/500/503 with backoff + jitter."""
    r = None
    for attempt in range(6):
        r = requests.post(
            url,
            headers={"x-goog-api-key": API_KEY, "Content-Type": "application/json"},
            json=body,
            timeout=120,
        )
        if r.status_code in (429, 500, 503):
            wait = min(2 ** attempt, 60) + random.uniform(0, 1)
            print(f"  {r.status_code} - retrying in {wait:.1f}s")
            time.sleep(wait)
            continue
        if r.status_code != 200:
            print("GOOGLE SAYS:", r.text)
        r.raise_for_status()
        return r.json()
    if r is not None:
        print("GOOGLE SAYS:", r.text)
        r.raise_for_status()
    raise RuntimeError("post_with_retry exited without a response")


def embed_query(text: str) -> list:
    """Embed ONE user question. Note: RETRIEVAL_QUERY, not RETRIEVAL_DOCUMENT."""
    body = {
        "model": f"models/{EMBED_MODEL}",
        "content": {"parts": [{"text": text}]},
        "taskType": "RETRIEVAL_QUERY",
        "outputDimensionality": 768,
    }
    data = post_with_retry(f"{BASE_URL}/{EMBED_MODEL}:embedContent", body)
    return normalize(data["embedding"]["values"])


def connect():
    return psycopg.connect(DATABASE_URL)