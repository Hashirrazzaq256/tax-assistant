import json
import re
import statistics
from collections import Counter

IN_FILE = "data/clean_pages.jsonl"
OUT_FILE = "data/chunks.jsonl"
ORDINANCE = "income_tax_ordinance_2001.pdf"
FAQS = "FAQs.pdf"
CHARTER = "taxpayers_charter.pdf"
MAX_CHARS = 1500

SECTION_RE = re.compile(r"^\s*(\d+[A-Z]{0,3})\.\s+(.{2,150}?)\.\s*[—–-]")
CAND_RE = re.compile(r"^\s*\d+[A-Z]{0,3}\.\s+[A-Z]")
MARKER_RE = re.compile(r"^\s*\d+\[\s*")


def match_heading(line: str, next_line: str):
    """Return a match (number, title) if this line starts a section, else None."""
    line = MARKER_RE.sub("", line)
    m = SECTION_RE.match(line)
    if m:
        return m
    if CAND_RE.match(line):
        return SECTION_RE.match(line.rstrip() + " " + next_line.strip())
    return None


def split_by_size(text: str, max_chars: int = MAX_CHARS) -> list:
    """Cut long text into pieces of about max_chars, only at line breaks."""
    parts, current, size = [], [], 0
    for line in text.split("\n"):
        if size + len(line) > max_chars and current:
            parts.append("\n".join(current).strip())
            current, size = [], 0
        current.append(line)
        size += len(line) + 1
    if current:
        parts.append("\n".join(current).strip())
    return [p for p in parts if p]


def split_sections(pages: list) -> list:
    """Join Ordinance pages and group lines into sections (or schedule parts)."""
    sections = []
    current = None
    for p in pages:
        is_schedule = "Schedule" in p["chapter"]
        lines = p["text"].split("\n")
        for i, line in enumerate(lines):
            next_line = lines[i + 1] if i + 1 < len(lines) else ""
            if is_schedule:
                heading = None
                start_new = current is None or current["title"] != p["chapter"]
            else:
                heading = match_heading(line, next_line)
                start_new = current is None or heading is not None

            if start_new:
                if current is not None:
                    sections.append(current)
                if heading:
                    current = {
                        "section": heading.group(1),
                        "title": heading.group(2).strip(),
                        "chapter": p["chapter"],
                        "page": p["page"],
                        "lines": [],
                    }
                else:
                    current = {
                        "section": "",
                        "title": p["chapter"],
                        "chapter": p["chapter"],
                        "page": p["page"],
                        "lines": [],
                    }
            current["lines"].append(line)

    if current is not None:
        sections.append(current)
    return sections


def split_faqs(text: str) -> list:
    """Return a list of (question, answer) pairs."""
    lines = [l.strip() for l in text.split("\n")]
    q_ends = [i for i, l in enumerate(lines) if l.endswith("?")]
    starts = []
    for q_end in q_ends:
        start = q_end
        while start > 0 and lines[start - 1] != "":
            start -= 1
        starts.append(start)

    result = []
    for k, (start, q_end) in enumerate(zip(starts, q_ends)):
        question = " ".join(lines[start : q_end + 1])
        next_start = starts[k + 1] if k + 1 < len(starts) else len(lines)
        answer = "\n".join(l for l in lines[q_end + 1 : next_start] if l)
        result.append((question, answer))
    return result


def main() -> None:
    with open(IN_FILE, encoding="utf-8") as f:
        pages = [json.loads(line) for line in f]

    chunks = []

    # Ordinance
    ord_pages = [p for p in pages if p["source"] == ORDINANCE]
    sections = split_sections(ord_pages)
    for s in sections:
        if s["section"]:
            label = f"Section {s['section']} ({s['title']}), {s['chapter']}"
        else:
            label = s["chapter"]
        for part in split_by_size("\n".join(s["lines"])):
            chunks.append(
                {
                    "source": ORDINANCE,
                    "label": label,
                    "page": s["page"],
                    "doc_date": ord_pages[0]["doc_date"],
                    "text": f"[{label}]\n{part}",
                }
            )

    # FAQs
    faq_pages = [p for p in pages if p["source"] == FAQS]
    faq_text = "\n".join(p["text"] for p in faq_pages)
    for q, a in split_faqs(faq_text):
        chunks.append(
            {
                "source": FAQS,
                "label": "IRIS FAQ",
                "page": None,
                "doc_date": faq_pages[0]["doc_date"],
                "text": f"[IRIS FAQ]\nQ: {q}\nA: {a}",
            }
        )

    # Charter
    charter_pages = [p for p in pages if p["source"] == CHARTER]
    for p in charter_pages:
        label = f"Taxpayers' Charter p.{p['page']}"
        for part in split_by_size(p["text"]):
            chunks.append(
                {
                    "source": CHARTER,
                    "label": label,
                    "page": p["page"],
                    "doc_date": p["doc_date"],
                    "text": f"[{label}]\n{part}",
                }
            )

    with open(OUT_FILE, "w", encoding="utf-8") as out:
        for c in chunks:
            out.write(json.dumps(c, ensure_ascii=False) + "\n")

    sizes = [len(c["text"]) for c in chunks]
    print("Sections:", len(sections), "| numbered:", sum(1 for s in sections if s["section"]))
    print("Chunks per source:", Counter(c["source"] for c in chunks))
    print("Total chunks:", len(chunks))
    print("Chunk size -> median:", statistics.median(sizes), "| max:", max(sizes))
    print("\n--- Section 149 labels ---")
    print([c["label"] for c in chunks if c["label"].startswith("Section 149 ")])
    print("\n--- One FAQ chunk ---")
    print([c for c in chunks if c["source"] == FAQS][17]["text"][:300])


if __name__ == "__main__":
    main()