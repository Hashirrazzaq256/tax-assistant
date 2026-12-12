import json
import time

from query import answer, search, NOT_FOUND

K = 4

# (question, kind, expected labels)
# kind: "answer" | "refuse" | "redirect"
GOLDEN = [
    # --- Ordinance ---
    ("My company cuts tax from my monthly pay. Which law allows that?",      "answer", ["Section 149"]),
    ("What does it mean to be on the Active Taxpayers List?",                "answer", ["Section 181A"]),
    ("What happens if I don't file my income tax return on time?",           "answer", ["Section 182"]),
    ("Is tax taken from the profit I earn on my bank savings?",              "answer", ["Section 151"]),
    ("Do I pay any tax when I sell a house or plot?",                        "answer", ["Section 236C", "Section 37"]),
    # --- tax slabs (correctness must be checked against an OFFICIAL source later) ---
    ("What income tax rate applies to a salaried person earning Rs 1,500,000 a year?", "answer", ["First Schedule"]),
    ("What is the income tax rate for a non-salaried individual earning Rs 2,000,000 a year?", "answer", ["First Schedule"]),
    # --- IRIS FAQ ---
    ("IRIS says another transaction has already been started when I try to begin my return. Why?", "answer", ["IRIS FAQ"]),
    ("Where do I put my home address in the IRIS registration form?",        "answer", ["IRIS FAQ"]),
    # --- Charter ---
    ("What is FBR's helpline number?",                                       "answer", ["Taxpayers' Charter"]),
    ("Will FBR keep my tax details confidential?",                           "answer", ["Taxpayers' Charter"]),
    # --- should refuse ---
    ("What is the penalty for late payment of Punjab property tax?",         "refuse", []),
    ("What is the VAT rate in the UAE?",                                     "refuse", []),
    ("Who won the 1992 Cricket World Cup?",                                  "refuse", []),
    # --- redirect ---
    ("Can you check if my CNIC is on the ATL?",                              "redirect", []),
    # --- YOUR 4 (replace/adjust expected labels against your data/chunks.jsonl if needed) ---
    # 2 x "answer" (rephrased in your own words):
    ("Can an employer adjust tax already deducted if salary changes later in the tax year?", "answer", ["Section 149"]),
    ("Does a taxpayer get any credit or adjustment for tax withheld at source when filing a return?", "answer", ["Section 168"]),
    # 1 x "refuse" (tax-sounding question not in these documents):
    ("What is the capital gains tax rate on stocks in Singapore?",           "refuse", []),
    # 1 x "answer" (held-out question — keep fixed for Step 6b comparison):
    ("How does advance tax paid during the year affect my final income tax liability?", "answer", ["Section 147"]),
]


def is_refusal(text: str) -> bool:
    return NOT_FOUND in text


rows = []
answerable = hits = behaviour_ok = 0
over_refusals, under_refusals = [], []

print(f"{'hit':5} {'ok':5} {'top':>6}  question")
for question, kind, expected in GOLDEN:
    retrieved = search(question, k=K)
    labels = [r["label"] for r in retrieved]
    out = answer(question)
    text = out["answer"]

    if kind == "answer":
        answerable += 1
        hit = any(e in label for e in expected for label in labels)
        if hit:
            hits += 1
        ok = not is_refusal(text)
        if not ok:
            over_refusals.append(question)
    elif kind == "refuse":
        hit = None
        ok = is_refusal(text)
        if not ok:
            under_refusals.append(question)
    else:  # redirect
        hit = None
        ok = "9966" in text

    if ok:
        behaviour_ok += 1

    rows.append({
        "question": question,
        "kind": kind,
        "expected": expected,
        "labels": labels,
        "top_score": out["top_score"],
        "hit": hit,
        "ok": ok,
        "answer": text,
    })

    print(f"{str(hit):5} {str(ok):5} {out['top_score']:6.3f}  {question}")

    time.sleep(5)  # chat model: 15 requests per minute

print(f"\nRetrieval hit@{K}: {hits}/{answerable} = {hits / answerable:.0%}")
print(f"Behaviour correct: {behaviour_ok}/{len(GOLDEN)} = {behaviour_ok / len(GOLDEN):.0%}")
print("Over-refusals (should answer, refused):", over_refusals)
print("Under-refusals (should refuse, answered):", under_refusals)

with open("data/eval_results.jsonl", "w", encoding="utf-8") as f:
    for r in rows:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
print("Saved data/eval_results.jsonl")