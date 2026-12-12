import os
import json
from pypdf import PdfReader

CORPUS_DIR = "corpus"
OUT_FILE = "data/pages.jsonl"


DOC_DATES = {
    "income_tax_ordinance_2001.pdf": "2026-06-30",
    "taxpayers_charter.pdf": "unknown",              #(no date mentioned)
    "FAQs.pdf": "2023-01-20",                           #(no date mentioned)
}

os.makedirs("data", exist_ok=True)

total_pages = 0
empty_pages = 0
total_chars = 0

with open(OUT_FILE, "w", encoding="utf-8") as out:
    for filename in sorted(os.listdir(CORPUS_DIR)):
        if not filename.endswith(".pdf"):
            continue
        reader = PdfReader(os.path.join(CORPUS_DIR, filename))
        print(f"{filename}: {len(reader.pages)} pages")

        for page_num, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""
            total_chars += len(text)
            total_pages += 1
            if len(text.strip()) < 50:
                empty_pages += 1
            record = {
                "page": page_num,
                "source": filename,
                "doc_date": DOC_DATES.get(filename, "unknown"),
                "text": text,
            }
            out.write(json.dumps(record, ensure_ascii=False) + "\n")
avg_chars = total_chars / total_pages if total_pages > 0 else 0
print(f"\nTotal pages: {total_pages}")
print(f"Empty pages: {empty_pages}")
print(f"Average characters per page: {avg_chars:.1f}")


