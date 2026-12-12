# Pakistan Taxpayer Assistant

A RAG (retrieval-augmented generation) assistant that answers questions for individual taxpayers in Pakistan, using only official FBR documents, with citations.

**Live demo:** https://tax-assistant-1c3p.onrender.com/
*(Free hosting: the first visit after 15 minutes of inactivity takes about a minute to wake up.)*

> General information only, not professional tax advice.

## Why I built this
Pakistan's income tax law is spread across hundreds of pages of legal text, and most taxpayers can't easily find the rule that applies to them. The Income Tax Ordinance alone is over 500 pages, full of amendments and footnotes. I wanted a tool that answers plain-language questions from the official FBR documents, shows exactly where each answer comes from, and says "I don't know" instead of guessing.

## What it can answer
Questions grounded in three FBR documents:

| Document | Version used |
|---|---|
| Income Tax Ordinance, 2001 | Updated up to 30 June 2026 |
| IRIS FAQs | January 2023 |
| FBR Taxpayers' Charter | — |

Examples: tax deduction from salary (s.149), the Active Taxpayers List (s.181A), late-filing penalties (s.182), salaried and non-salaried tax slabs (First Schedule), IRIS problems.

If the answer is not in the documents, it says so instead of guessing.

## How it works

```mermaid
flowchart LR
    A[FBR PDFs<br/>859 pages] --> B[Clean<br/>cut amendment footnotes]
    B --> C[Structure-aware chunking<br/>sections, FAQ pairs, schedules]
    C --> D[Embed<br/>gemini-embedding-001, 768d]
    D --> E[(Neon Postgres<br/>+ pgvector)]
    Q[User question] --> F[Embed query]
    F --> E
    E --> G{Top score ≥ 0.56?}
    G -- no --> N[Not found]
    G -- yes --> H[Gemini flash-lite<br/>answers only from top 4 chunks,<br/>with citations]
```

1. **Ingest and clean.** 859 PDF pages were extracted. The Ordinance's footnotes contain old, superseded tax tables, so they were removed. That was about 38% of the Ordinance's text (2,013,651 → 1,239,791 characters).
2. **Chunk by structure.** The Ordinance is split by section, the FAQs into question–answer pairs, and the schedules by part. Every chunk starts with a label, like `[Section 149 (Salary)]`. Result: 1,114 chunks.
3. **Embed and store.** Each chunk is embedded once with `gemini-embedding-001` (768 dimensions, normalized) and stored in Neon Postgres with pgvector.
4. **Retrieve.** The question is embedded, and the top 4 chunks are found by cosine similarity.
5. **Gate.** If the best score is below 0.56, the question is unrelated, so the app answers "not found" without calling the LLM.
6. **Generate.** Gemini answers **only** from the retrieved chunks, cites them, and uses an exact "not found" phrase when the answer isn't there.

## Evaluation
A test set of 19 questions: 14 should be answered, 4 should be refused (tax-sounding but not in the documents, or unrelated), and 1 is a personal ATL lookup that should be redirected to FBR.

| Metric | Before fix | After fix |
|---|---|---|
| Retrieval hit@4 | 14/14 | 14/14 |
| Correct behaviour (automatic check) | 18/19 | 19/19 |
| Correct behaviour (after reading every answer) | 17/19 | **19/19** |
| Over-refusals (should answer, refused) | 1 | 0 |
| Under-refusals (should refuse, answered) | 0 | 0 |

### The tax-slab bug, and the fix
The baseline failed both tax-slab questions:
- **Non-salaried:** it refused to answer.
- **Salaried:** it showed two conflicting tables.

**Root cause:** in the Ordinance PDF, the sentence that says who a table applies to ("every individual... except a salaried individual") ended up in a different chunk from the table itself. Leftover footnote text from an old, omitted table sat between them. One chunk even ended with the salaried clause right after the non-salaried table.

**Fix:** a special splitter (`fix_slabs.py`) that keeps each clause with its own table and skips the leftover footnote text. It replaced 3 broken chunks with 2 clean ones, patched in the database without re-embedding the whole corpus.

**Result:** both questions now retrieve the correct table first, and no other test changed.

**Lesson:** retrieval hit@4 was 14/14 *before* the fix too. The label check saw "First Schedule" and counted a hit, even though the answers were wrong. Only the behaviour check and reading the answers caught the bug.

## Safety and privacy
- **CNIC guard in code:** a question containing a CNIC number is never sent to the LLM or the embedding API. The user is pointed to FBR's ATL check (SMS to 9966).
- **No question logging:** errors log only the error type.
- **Rate limiting:** a global per-minute and per-day cap protects the free API quota.
- **Refusals show no sources.**
- Model output is shown as plain text, never as HTML.

## Key decisions
| Decision | Why |
|---|---|
| Structure-aware chunking, not fixed-size | Legal text has natural units (sections, clauses). Fixed-size chunks split a rule from its table. |
| Cleaning footnotes before chunking | Footnotes hold superseded rates, which would give confidently wrong answers. |
| pgvector on Neon, exact search (no ANN index) | 1,114 rows is small; exact search is fast enough and has perfect recall. |
| Relevance gate (0.56) + an LLM "not found" phrase | Two layers: the gate blocks unrelated questions cheaply; the LLM refuses near-domain questions the documents don't cover. |
| Sync `def` endpoints in FastAPI | The HTTP and database clients are blocking, so FastAPI runs them in a thread pool. |
| One fix at a time, measured | Every change is checked against the same test set. |

## Known limitations
- Footnote text that continues onto the next page can survive cleaning. It was fixed only where the eval found it (Division I tax tables).
- Some large chunks carry their group's starting page number, not their exact page.
- The Sources line lists all 4 retrieved chunks, not only the ones the answer cites.
- For slab questions, the model gives the formula, not the final amount.
- The redirect check in the eval only looks for "9966", which also appears in some normal answers.
- The rate limit is global and in memory, so it resets when the server restarts.
- A small test set (19 questions), checked by one person.
- The documents are fixed versions. Tax law changes, so always verify with FBR.

## Tech stack
Python · FastAPI · Gemini API (`gemini-embedding-001`, `gemini-3.5-flash-lite`) · Neon Postgres + pgvector · psycopg · pypdf · Render

## Run it locally
1. Clone the repo and create a virtual environment.
2. `pip install -r requirements.txt pypdf`
3. Create a `.env` file with `GEMINI_API_KEY` and `DATABASE_URL`.
4. Download the FBR PDFs into `corpus/`.
5. Build the index: `python ingest.py` → `clean.py` → `split.py` → `db_setup.py` → `index.py` → `fix_slabs.py`
6. Run the app: `uvicorn app:app --reload`, then open http://127.0.0.1:8000
7. Evaluate: `python eval.py`

## What I learned
- **Data cleaning > model tuning:** 38% of the Ordinance PDF was outdated amendment footnotes. Stripping them prevented confidently wrong answers.
- **Retrieval metrics can lie:** `hit@4` stayed 14/14 even when tax-slab queries failed. Reading the actual end-to-end answers is what caught the broken chunks.
- **Structure-aware chunking:** Size-based splits inside a large schedule separated tax tables from their eligibility clauses. Keeping each clause bound to its table fixed the conflicting-slab bug.

## Author
**Hashir Razzaq**
- GitHub: [hashirrazzaq256](https://github.com/hashirrazzaq256)
- LinkedIn: [hashirrazzaq256](https://www.linkedin.com/in/hashirrazzaq256)
