from query import search

for r in search("What is the income tax rate for a non-salaried individual earning Rs 2,000,000 a year?"):
    print(f"\n--- {r['score']:.3f} {r['label']} (page {r['page']}) ---")
    print(r["text"][:1500])