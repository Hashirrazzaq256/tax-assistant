import os
import psycopg
from dotenv import load_dotenv

load_dotenv()
DATABASE_URL = os.environ["DATABASE_URL"]

CREATE_SQL = """
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS chunks (
    id        INTEGER PRIMARY KEY,
    source    TEXT NOT NULL,
    label     TEXT NOT NULL,
    page      INTEGER,
    doc_date  TEXT,
    text      TEXT NOT NULL,
    embedding VECTOR(768) NOT NULL
);
"""


def to_vector_literal(vec: list) -> str:
    """[0.1, 0.2] -> "[0.1,0.2]" (the text format pgvector understands)."""
    return "[" + ",".join(str(x) for x in vec) + "]"


with psycopg.connect(DATABASE_URL) as conn:
    with conn.cursor() as cur:

        cur.execute(CREATE_SQL)
        conn.commit()
        print("Table ready.")


        a = [0.0] * 768
        a[0] = 1.0
        b = [0.0] * 768
        b[1] = 1.0


        cur.execute(
            "INSERT INTO chunks (id, source, label, page, doc_date, text, embedding) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s::vector)",
            (-1, "test", "test", None, None, "test A", to_vector_literal(a)),
        )
        cur.execute(
            "INSERT INTO chunks (id, source, label, page, doc_date, text, embedding) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s::vector)",
            (-2, "test", "test", None, None, "test B", to_vector_literal(b)),
        )
        conn.commit()


        cur.execute(
            "SELECT text, embedding <=> %s::vector AS distance "
            "FROM chunks ORDER BY distance LIMIT 2",
            (to_vector_literal(a),),
        )
        for text, distance in cur.fetchall():
            print(f"{text}  distance {distance}")

        # 5. clean up
        cur.execute("DELETE FROM chunks WHERE id < 0")
        conn.commit()

        # 6. count the rows left
        cur.execute("SELECT COUNT(*) FROM chunks")
        print(f"Rows left: {cur.fetchone()[0]}")