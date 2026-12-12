import json

IN_FILE = "data/pages.jsonl"
OUT_FILE = "data/clean_pages.jsonl"
ORDINANCE = "income_tax_ordinance_2001.pdf"
BODY_START_PAGE = 20          # pages 1–19 are the table of contents

# words found in amendment footnotes
KEYWORDS = ["substituted", "inserted", "omitted", "added by", "added through",
            "renumbered", "finance act", "read as follows"]


def is_footnote_start(line: str) -> bool:
    """True if this line looks like the first line of an amendment footnote."""
    s = line.strip()
    if not s or not s[0].isdigit():
        return False
    first_word = s.split()[0]
    if first_word.endswith("."):
        return False
    if "[" in first_word:
        return False
    low = s.lower()
    return any(k in low for k in KEYWORDS)


def clean_page(text: str):
    """Return (chapter, cleaned_text) for one Ordinance page."""
    chapter = ""
    kept = []
    header_done = False
    number_done = False

    for line in text.split("\n"):
        s = line.strip()
        if not header_done and "__" in s:
            chapter = s.split("__")[0].strip()
            header_done = True
            continue
        if not number_done and s.isdigit():
            number_done = True
            continue
        if s == "..":
            continue
        if is_footnote_start(line):
            break
        kept.append(line)


    return chapter, "\n".join(kept).strip()


pages_in = pages_out = footnote_pages = 0
chars_before = chars_after = 0

with open(IN_FILE, encoding="utf-8") as f_in, open(OUT_FILE, "w", encoding="utf-8") as f_out:
    for raw in f_in:
        rec = json.loads(raw)
        pages_in += 1
        rec["chapter"] = ""

        if rec["source"] == ORDINANCE:
            if rec["page"] < BODY_START_PAGE:
                continue
            if any(is_footnote_start(l) for l in rec["text"].split("\n")):
                footnote_pages += 1
            chars_before += len(rec["text"])
            chapter, cleaned = clean_page(rec["text"])
            rec["chapter"] = chapter
            rec["text"] = cleaned
            chars_after += len(cleaned)
            if rec["page"] in (333, 523):
                print(f"\n--- Page {rec['page']} ---")
                print(rec["text"])


        f_out.write(json.dumps(rec, ensure_ascii=False) + "\n")
        pages_out += 1

print(f"\nPages in: {pages_in}, pages out: {pages_out}")
print(f"Ordinance pages with footnotes cut: {footnote_pages}")
print(f"Ordinance characters: {chars_before:,} -> {chars_after:,}")