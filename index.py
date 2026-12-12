import json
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

EMBED_MODEL = "gemini-embedding-001"
BATCH_URL = f"https://generativelanguage.googleapis.com/v1beta/models/{EMBED_MODEL}:batchEmbedContents"
CHUNKS_FILE = "data/chunks.jsonl"
BATCH_SIZE = 20
PAUSE_SECONDS = 20        # ~3 batches per minute: stays under the tokens-per-minute limit

INSERT_SQL = (
    "INSERT INTO chunks (id, source, label, page, doc_date, text, embedding) "
    "VALUES (%s, %s, %s, %s, %s, %s, %s::vector)"
)


def to_vector_literal(vec: list) -> str:
    return "[" + ",".join(str(x) for x in vec) + "]"


def normalize(v: list) -> list:
    length = math.sqrt(sum(x * x for x in v))
    if length == 0:
        return v
    return [x / length for x in v]


def post_with_retry(body: dict) -> dict:
    """Retry rate limits (429) and server errors (500/503) with backoff + jitter."""
    r = None
    for attempt in range(6):
        r = requests.post(
            BATCH_URL,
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


# ---------- NEW LOGIC 1 ----------
def embed_batch(texts: list) -> list:
    """Embed many texts in ONE API call. Returns normalized vectors, same order."""
    requests_payload = [
        {
            "model": f"models/{EMBED_MODEL}",
            "content": {"parts": [{"text": t}]},
            "taskType": "RETRIEVAL_DOCUMENT",
            "outputDimensionality": 768,
        }
        for t in texts
    ]
    body = {"requests": requests_payload}
    data = post_with_retry(body)
    raw_embeddings = data.get("embeddings", [])
    vectors = [normalize(e["values"]) for e in raw_embeddings]
    if len(vectors) != len(texts):
        raise ValueError(f"Expected {len(texts)} embeddings, got {len(vectors)}")
    return vectors


# ---------- main ----------
def main() -> None:
    with open(CHUNKS_FILE, encoding="utf-8") as f:
        chunks = [json.loads(line) for line in f]
    for i, c in enumerate(chunks):
        c["id"] = i                                   # id = line number

    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM chunks")
            done = {row[0] for row in cur.fetchall()}  # a set: fast "is it already there?"
            todo = [c for c in chunks if c["id"] not in done]
            print(f"{len(done)} already indexed, {len(todo)} to go")

            # ---------- NEW LOGIC 2 ----------
            for start in range(0, len(todo), BATCH_SIZE):
                batch = todo[start : start + BATCH_SIZE]
                vectors = embed_batch([c["text"] for c in batch])
                for c, vec in zip(batch, vectors):
                    cur.execute(
                        INSERT_SQL,
                        (
                            c["id"],
                            c["source"],
                            c["label"],
                            c["page"],
                            c["doc_date"],
                            c["text"],
                            to_vector_literal(vec),
                        ),
                    )
                conn.commit()                       # save after EVERY batch
                print(f"{len(done) + start + len(batch)}/{len(chunks)} indexed")
                if start + BATCH_SIZE < len(todo):
                    time.sleep(PAUSE_SECONDS)

            cur.execute("SELECT COUNT(*) FROM chunks")
            print("Rows in table:", cur.fetchone()[0])


if __name__ == "__main__":
    main()