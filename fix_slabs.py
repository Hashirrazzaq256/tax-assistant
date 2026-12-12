import json

from common import connect, to_vector_literal
from index import embed_batch      # check: index.py runs main() only under if __name__ == "__main__"

DRY_RUN = False                     # first run True: prints only. Then set False.

IN_FILE = "data/clean_pages.jsonl"
OUT_FILE = "data/chunks_patch.jsonl"
SOURCE = "income_tax_ordinance_2001.pdf"
OLD_LABEL = "First Schedule – Part I"

LABEL_1 = "First Schedule – Part I, Division I (1) – Individuals and AOPs other than salaried"
LABEL_2 = "First Schedule – Part I, Division I (2) – Salaried individuals (salary over 75% of taxable income)"

# one unique phrase from each broken chunk (I checked: each matches exactly 1 chunk)
OLD_MARKERS = ["except a salaried individual", "Rs. 1,610,000 + 45%", "Rs. 6,000 + 11%"]


def find(text, marker, start=0):
    """Like text.find(), but crashes loudly if the marker is missing."""
    i = text.find(marker, start)
    if i == -1:
        raise ValueError(f"Marker not found: {marker!r}")
    return i


def split_division_one(pages):
    sched = [p for p in pages
             if p["source"] == SOURCE and p["chapter"] == OLD_LABEL]

    # join the pages into one text, and remember where each page starts
    text = ""
    starts = []                                  # (character offset, page number)
    for p in sched:
        starts.append((len(text), p["page"]))
        text += p["text"] + "\n"

    def page_at(pos):
        """Page number for a character position in the joined text."""
        page = starts[0][1]
        for offset, pg in starts:
            if offset <= pos:
                page = pg
        return page

    # ---------- NEW LOGIC ----------
    a = find(text, "(1) Subject to clause (2)")                     # clause (1) starts
    b = find(text, "1[  ]", a)                                       # omitted-table marker = end of clause sentence
    t = find(text, "1[TABLE", b)                                     # the real table starts (spill is between b and t)
    c = find(text, "(2) Where the income of an individual", t)       # clause (2) starts
    d = find(text, "Division II", c)                                 # clause (2) ends

    clause1 = text[a:b].strip() + "\n" + text[t:c].strip()          # sentence + its table, spill skipped
    clause2 = text[c:d].strip()

    doc_date = sched[0]["doc_date"]
    return [
        {"source": SOURCE, "label": LABEL_1, "page": page_at(a), "doc_date": doc_date,
         "text": f"[{LABEL_1}]\n{clause1}"},
        {"source": SOURCE, "label": LABEL_2, "page": page_at(c), "doc_date": doc_date,
         "text": f"[{LABEL_2}]\n{clause2}"},
    ]


FIND_OLD_SQL = "SELECT id FROM chunks WHERE source = %s AND label = %s AND text LIKE %s"
DELETE_SQL = "DELETE FROM chunks WHERE id = %s"
INSERT_SQL = """INSERT INTO chunks (id, source, label, page, doc_date, text, embedding)
                VALUES (%s, %s, %s, %s, %s, %s, %s::vector)"""


def main():
    with open(IN_FILE, encoding="utf-8") as f:
        pages = [json.loads(line) for line in f]
    new_chunks = split_division_one(pages)

    for ch in new_chunks:
        print(ch["label"], "| page", ch["page"], "|", len(ch["text"]), "chars")

    with connect() as conn:
        old_ids = []
        for m in OLD_MARKERS:
            rows = conn.execute(FIND_OLD_SQL, (SOURCE, OLD_LABEL, f"%{m}%")).fetchall()
            old_ids += [r[0] for r in rows]
        print("Old ids to replace:", old_ids)
        if len(old_ids) != 3:
            raise RuntimeError("Expected exactly 3 old chunks. Stop and check.")

        if DRY_RUN:
            print("DRY RUN: nothing changed.")
            return

        # embed FIRST: if the API fails, nothing has been deleted yet
        vectors = embed_batch([ch["text"] for ch in new_chunks])

        next_id = conn.execute("SELECT MAX(id) FROM chunks").fetchone()[0] + 1
        for i in old_ids:
            conn.execute(DELETE_SQL, (i,))
        for n, (ch, vec) in enumerate(zip(new_chunks, vectors)):
            conn.execute(INSERT_SQL, (next_id + n, ch["source"], ch["label"], ch["page"],
                                      ch["doc_date"], ch["text"], to_vector_literal(vec)))
        conn.commit()                               # deletes + inserts saved together
        print("Rows in table:", conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0])

    with open(OUT_FILE, "w", encoding="utf-8") as f:
        for ch in new_chunks:
            f.write(json.dumps(ch, ensure_ascii=False) + "\n")
    print("Saved", OUT_FILE)


if __name__ == "__main__":
    main()